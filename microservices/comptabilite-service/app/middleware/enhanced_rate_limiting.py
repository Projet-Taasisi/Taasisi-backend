"""
Middleware de rate limiting renforcé pour le service de comptabilité
Protection spécialisée pour les endpoints financiers sensibles
"""
import os
import time
import json
import logging
import hashlib
from typing import Dict, Optional, Any, Tuple
from fastapi import Request, Response, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
import redis.asyncio as redis
import asyncio

logger = logging.getLogger("comptabilite-service.rate_limiting")

class ComptabiliteRateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware de rate limiting spécialisé pour les opérations financières"""
    
    def __init__(self, app):
        super().__init__(app)
        self.redis_client: Optional[redis.Redis] = None
        self.local_cache: Dict[str, Dict[str, Any]] = {}
        self.cache_cleanup_interval = 300  # 5 minutes
        self.last_cleanup = time.time()
        
        # Configuration des limites par endpoint financier
        self.endpoint_limits = {
            # Endpoints financiers critiques - très restrictifs
            "/api/factures": {"limit": 20, "window": 60, "burst": 5},
            "/api/paiements": {"limit": 15, "window": 60, "burst": 3},
            "/api/verification": {"limit": 30, "window": 60, "burst": 10},
            "/api/approbations": {"limit": 10, "window": 60, "burst": 2},
            
            # Endpoints de configuration - modérément restrictifs
            "/api/categories-frais": {"limit": 50, "window": 60, "burst": 15},
            "/api/configurations-frais": {"limit": 40, "window": 60, "burst": 10},
            
            # Endpoints de consultation - moins restrictifs
            "/api/monitoring": {"limit": 100, "window": 60, "burst": 30},
            
            # Limite par défaut
            "default": {"limit": 60, "window": 60, "burst": 20}
        }
        
        # Initialiser Redis
        asyncio.create_task(self.init_redis())
    
    async def init_redis(self):
        """Initialise la connexion Redis"""
        try:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/6")
            self.redis_client = redis.from_url(redis_url)
            await self.redis_client.ping()
            logger.info("Connexion Redis établie pour le rate limiting comptabilité")
        except Exception as e:
            logger.warning(f"Redis non disponible pour rate limiting: {e}. Utilisation du cache local.")
            self.redis_client = None
    
    async def close_redis(self):
        """Ferme la connexion Redis"""
        if self.redis_client:
            await self.redis_client.close()
    
    def get_endpoint_config(self, path: str) -> Dict[str, int]:
        """Obtient la configuration de limite pour un endpoint"""
        # Chercher une correspondance exacte d'abord
        if path in self.endpoint_limits:
            return self.endpoint_limits[path]
        
        # Chercher une correspondance par préfixe
        for endpoint_pattern, config in self.endpoint_limits.items():
            if endpoint_pattern != "default" and path.startswith(endpoint_pattern):
                return config
        
        # Retourner la configuration par défaut
        return self.endpoint_limits["default"]
    
    def get_client_identifier(self, request: Request) -> str:
        """Obtient un identifiant unique pour le client"""
        # Utiliser l'IP comme identifiant principal
        client_ip = request.client.host if request.client else "unknown"
        
        # Ajouter l'user-agent pour plus de granularité
        user_agent = request.headers.get("user-agent", "")
        user_agent_hash = hashlib.md5(user_agent.encode()).hexdigest()[:8]
        
        return f"{client_ip}:{user_agent_hash}"
    
    async def check_rate_limit_redis(self, key: str, limit: int, window: int, burst: int) -> Tuple[bool, Dict[str, Any]]:
        """Vérifie le rate limit avec Redis"""
        try:
            current_time = int(time.time())
            window_start = current_time - window
            
            # Pipeline pour atomicité
            pipe = self.redis_client.pipeline()
            
            # Nettoyer les anciennes entrées
            pipe.zremrangebyscore(key, 0, window_start)
            
            # Compter les requêtes dans la fenêtre
            pipe.zcard(key)
            
            # Ajouter la requête actuelle
            pipe.zadd(key, {str(current_time): current_time})
            
            # Définir l'expiration
            pipe.expire(key, window + 60)
            
            results = await pipe.execute()
            current_count = results[1] + 1  # +1 pour la requête actuelle
            
            # Vérifier la limite burst (requêtes rapides)
            recent_requests = await self.redis_client.zcount(key, current_time - 10, current_time)
            burst_exceeded = recent_requests > burst
            
            limit_exceeded = current_count > limit or burst_exceeded
            
            info = {
                "current_count": current_count,
                "limit": limit,
                "window": window,
                "burst_count": recent_requests,
                "burst_limit": burst,
                "reset_at": current_time + window,
                "burst_exceeded": burst_exceeded
            }
            
            return limit_exceeded, info
            
        except Exception as e:
            logger.error(f"Erreur Redis rate limiting: {e}")
            # Fallback vers le cache local
            return await self.check_rate_limit_local(key, limit, window, burst)
    
    async def check_rate_limit_local(self, key: str, limit: int, window: int, burst: int) -> Tuple[bool, Dict[str, Any]]:
        """Vérifie le rate limit avec le cache local"""
        current_time = time.time()
        
        # Nettoyer le cache périodiquement
        if current_time - self.last_cleanup > self.cache_cleanup_interval:
            await self.cleanup_local_cache()
            self.last_cleanup = current_time
        
        if key not in self.local_cache:
            self.local_cache[key] = {
                "requests": [],
                "created_at": current_time
            }
        
        cache_entry = self.local_cache[key]
        
        # Nettoyer les anciennes requêtes
        window_start = current_time - window
        cache_entry["requests"] = [
            req_time for req_time in cache_entry["requests"] 
            if req_time > window_start
        ]
        
        # Ajouter la requête actuelle
        cache_entry["requests"].append(current_time)
        
        current_count = len(cache_entry["requests"])
        
        # Vérifier la limite burst
        recent_requests = sum(1 for req_time in cache_entry["requests"] if req_time > current_time - 10)
        burst_exceeded = recent_requests > burst
        
        limit_exceeded = current_count > limit or burst_exceeded
        
        info = {
            "current_count": current_count,
            "limit": limit,
            "window": window,
            "burst_count": recent_requests,
            "burst_limit": burst,
            "reset_at": int(current_time + window),
            "burst_exceeded": burst_exceeded
        }
        
        return limit_exceeded, info
    
    async def cleanup_local_cache(self):
        """Nettoie le cache local des entrées expirées"""
        current_time = time.time()
        keys_to_remove = []
        
        for key, entry in self.local_cache.items():
            # Supprimer les entrées plus anciennes que 1 heure
            if current_time - entry["created_at"] > 3600:
                keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self.local_cache[key]
        
        logger.debug(f"Cache local nettoyé: {len(keys_to_remove)} entrées supprimées")
    
    async def dispatch(self, request: Request, call_next):
        """Traite la requête avec rate limiting"""
        # Obtenir la configuration pour cet endpoint
        endpoint_config = self.get_endpoint_config(request.url.path)
        
        # Créer une clé unique pour ce client et endpoint
        client_id = self.get_client_identifier(request)
        cache_key = f"comptabilite:rate_limit:{client_id}:{request.url.path}"
        
        # Vérifier le rate limit
        if self.redis_client:
            limit_exceeded, info = await self.check_rate_limit_redis(
                cache_key, 
                endpoint_config["limit"], 
                endpoint_config["window"], 
                endpoint_config["burst"]
            )
        else:
            limit_exceeded, info = await self.check_rate_limit_local(
                cache_key, 
                endpoint_config["limit"], 
                endpoint_config["window"], 
                endpoint_config["burst"]
            )
        
        # Si la limite est dépassée, retourner une erreur
        if limit_exceeded:
            # Logger la violation pour les endpoints financiers
            if request.url.path.startswith(("/api/factures", "/api/paiements", "/api/verification")):
                logger.warning(
                    f"Rate limit dépassé pour endpoint financier: {request.url.path} "
                    f"par {client_id}. Count: {info['current_count']}/{info['limit']}, "
                    f"Burst: {info['burst_count']}/{info['burst_limit']}"
                )
            
            # Créer la réponse d'erreur avec headers informatifs
            response = Response(
                content=json.dumps({
                    "detail": "Limite de requêtes dépassée pour cet endpoint financier",
                    "retry_after": info["reset_at"] - int(time.time())
                }),
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                media_type="application/json"
            )
            
            # Ajouter les headers de rate limiting
            response.headers["X-RateLimit-Limit"] = str(info["limit"])
            response.headers["X-RateLimit-Remaining"] = str(max(0, info["limit"] - info["current_count"]))
            response.headers["X-RateLimit-Reset"] = str(info["reset_at"])
            response.headers["X-RateLimit-Burst-Limit"] = str(info["burst_limit"])
            response.headers["X-RateLimit-Burst-Remaining"] = str(max(0, info["burst_limit"] - info["burst_count"]))
            
            return response
        
        # Traiter la requête normalement
        response = await call_next(request)
        
        # Ajouter les headers de rate limiting à la réponse
        response.headers["X-RateLimit-Limit"] = str(info["limit"])
        response.headers["X-RateLimit-Remaining"] = str(max(0, info["limit"] - info["current_count"]))
        response.headers["X-RateLimit-Reset"] = str(info["reset_at"])
        response.headers["X-RateLimit-Burst-Limit"] = str(info["burst_limit"])
        response.headers["X-RateLimit-Burst-Remaining"] = str(max(0, info["burst_limit"] - info["burst_count"]))
        
        return response
    
    # Alias pour compatibilité
    def get_endpoint_limits(self, path: str) -> Dict[str, int]:
        return self.get_endpoint_config(path)

# Alias pour compatibilité avec les tests
ComptabiliteRateLimiter = ComptabiliteRateLimitMiddleware
