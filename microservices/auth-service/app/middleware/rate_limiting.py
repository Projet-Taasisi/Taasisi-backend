"""
Middleware de rate limiting pour le service auth
Protection contre les attaques par force brute et déni de service
"""

import asyncio
import time
import logging
from typing import Dict, Optional, Tuple
from fastapi import Request, Response, HTTPException
from fastapi.responses import JSONResponse
import redis.asyncio as aioredis
import os
from collections import defaultdict, deque

logger = logging.getLogger(__name__)

# Configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/4")
DEFAULT_RATE_LIMIT = int(os.getenv("DEFAULT_RATE_LIMIT", "100"))  # requêtes par minute
BURST_LIMIT = int(os.getenv("BURST_LIMIT", "20"))  # requêtes en rafale

# Cache local de fallback
local_cache: Dict[str, deque] = defaultdict(lambda: deque(maxlen=BURST_LIMIT * 2))
redis_client: Optional[aioredis.Redis] = None


class AuthRateLimitMiddleware:
    """Middleware de limitation de taux spécialisé pour l'authentification"""
    
    def __init__(self, app):
        self.app = app
        self.endpoint_limits = {
            "/health": {"limit": 1000, "window": 60, "burst": 100},
            "/": {"limit": 500, "window": 60, "burst": 50},
            "/api/auth/login": {"limit": 10, "window": 60, "burst": 3},  # Très restrictif
            "/api/auth/register": {"limit": 5, "window": 300, "burst": 2},  # 5 par 5min
            "/api/auth/refresh": {"limit": 30, "window": 60, "burst": 10},
            "/api/auth/logout": {"limit": 50, "window": 60, "burst": 20},
            "/api/users": {"limit": 100, "window": 60, "burst": 30},
            "default": {"limit": DEFAULT_RATE_LIMIT, "window": 60, "burst": BURST_LIMIT}
        }
    
    def get_client_id(self, request: Request) -> str:
        """Génère un identifiant unique pour le client"""
        # Utiliser l'IP réelle si disponible
        client_ip = (
            request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or
            request.headers.get("X-Real-IP") or
            request.client.host if request.client else "unknown"
        )
        
        # Pour les endpoints d'auth, ajouter l'endpoint pour plus de granularité
        endpoint = request.url.path
        if endpoint.startswith("/api/auth/"):
            return f"auth_rate_limit:{client_ip}:{endpoint}"
        
        return f"auth_rate_limit:{client_ip}:general"
    
    def get_endpoint_config(self, path: str) -> Dict[str, int]:
        """Récupère la configuration de rate limiting pour un endpoint"""
        # Chercher une correspondance exacte
        if path in self.endpoint_limits:
            return self.endpoint_limits[path]
        
        # Chercher une correspondance par préfixe pour les endpoints d'auth
        for endpoint_pattern, config in self.endpoint_limits.items():
            if endpoint_pattern != "default" and path.startswith(endpoint_pattern):
                return config
        
        # Configuration par défaut
        return self.endpoint_limits["default"]
    
    def get_endpoint_limits(self, path: str) -> Dict[str, int]:
        """Alias pour get_endpoint_config pour compatibilité tests"""
        return self.get_endpoint_config(path)
    
    async def check_rate_limit_redis(self, key: str, limit: int, window: int) -> Tuple[bool, Dict[str, int]]:
        """Vérifie la limite de taux avec Redis"""
        try:
            if not redis_client:
                raise Exception("Redis non disponible")
            
            current_time = int(time.time())
            window_start = current_time - window
            
            # Pipeline Redis pour atomicité
            pipe = redis_client.pipeline()
            
            # Supprimer les entrées expirées
            pipe.zremrangebyscore(key, 0, window_start)
            
            # Compter les requêtes dans la fenêtre
            pipe.zcard(key)
            
            # Ajouter la requête actuelle
            pipe.zadd(key, {str(current_time): current_time})
            
            # Définir l'expiration
            pipe.expire(key, window + 10)
            
            results = await pipe.execute()
            current_count = results[1]
            
            # Calculer les métadonnées
            reset_time = current_time + window
            remaining = max(0, limit - current_count - 1)
            
            return current_count < limit, {
                "limit": limit,
                "remaining": remaining,
                "reset": reset_time,
                "current": current_count + 1
            }
            
        except Exception as e:
            logger.warning(f"Erreur Redis rate limiting auth: {e}")
            return await self.check_rate_limit_local(key, limit, window)
    
    async def check_rate_limit_local(self, key: str, limit: int, window: int) -> Tuple[bool, Dict[str, int]]:
        """Vérifie la limite de taux avec cache local"""
        current_time = time.time()
        window_start = current_time - window
        
        # Nettoyer les entrées expirées
        requests = local_cache[key]
        while requests and requests[0] < window_start:
            requests.popleft()
        
        # Vérifier la limite
        current_count = len(requests)
        allowed = current_count < limit
        
        if allowed:
            requests.append(current_time)
        
        return allowed, {
            "limit": limit,
            "remaining": max(0, limit - current_count - (1 if allowed else 0)),
            "reset": int(current_time + window),
            "current": current_count + (1 if allowed else 0)
        }
    
    async def __call__(self, scope, receive, send):
        """Traite la requête avec rate limiting"""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        request = Request(scope, receive)
        
        # Générer l'identifiant client et configuration
        client_id = self.get_client_id(request)
        endpoint_config = self.get_endpoint_config(request.url.path)
        
        # Vérifier la limite de taux
        try:
            allowed, stats = await self.check_rate_limit_redis(
                client_id,
                endpoint_config["limit"],
                endpoint_config["window"]
            )
        except Exception as e:
            logger.error(f"Erreur rate limiting auth: {e}")
            # En cas d'erreur, autoriser la requête mais logger
            allowed, stats = True, {
                "limit": endpoint_config["limit"],
                "remaining": endpoint_config["limit"],
                "reset": int(time.time() + endpoint_config["window"]),
                "current": 1
            }
        
        # Si la limite est dépassée, retourner 429
        if not allowed:
            # Pour les endpoints d'auth, message plus spécifique
            if request.url.path.startswith("/api/auth/"):
                message = "Trop de tentatives d'authentification. Veuillez patienter."
                if request.url.path == "/api/auth/login":
                    message = "Trop de tentatives de connexion. Compte temporairement verrouillé."
            else:
                message = f"Trop de requêtes. Limite: {stats['limit']} par minute"
            
            response = JSONResponse(
                status_code=429,
                content={
                    "error": "Rate limit exceeded",
                    "message": message,
                    "retry_after": stats["reset"] - int(time.time()),
                    "endpoint": request.url.path
                },
                headers={
                    "X-RateLimit-Limit": str(stats["limit"]),
                    "X-RateLimit-Remaining": str(stats["remaining"]),
                    "X-RateLimit-Reset": str(stats["reset"]),
                    "Retry-After": str(stats["reset"] - int(time.time()))
                }
            )
            await response(scope, receive, send)
            return
        
        # Créer une nouvelle fonction send qui ajoute les headers
        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = dict(message.get("headers", []))
                headers[b"x-ratelimit-limit"] = str(stats["limit"]).encode()
                headers[b"x-ratelimit-remaining"] = str(stats["remaining"]).encode()
                headers[b"x-ratelimit-reset"] = str(stats["reset"]).encode()
                message["headers"] = list(headers.items())
            await send(message)
        
        # Traiter la requête
        await self.app(scope, receive, send_with_headers)


async def init_auth_rate_limiter():
    """Initialise le client Redis pour le rate limiting auth"""
    global redis_client
    try:
        redis_client = aioredis.from_url(
            REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5
        )
        await redis_client.ping()
        logger.info("Rate limiter Redis auth initialisé avec succès")
    except Exception as e:
        logger.warning(f"Impossible de se connecter à Redis pour rate limiting auth: {e}")
        logger.info("Utilisation du cache local pour rate limiting auth")
        redis_client = None


async def close_auth_rate_limiter():
    """Ferme la connexion Redis"""
    global redis_client
    if redis_client:
        try:
            await redis_client.close()
            logger.info("Connexion Redis rate limiter auth fermée")
        except Exception as e:
            logger.error(f"Erreur fermeture Redis rate limiter auth: {e}")
        finally:
            redis_client = None


# Alias pour compatibilité avec main.py et tests
RateLimitingMiddleware = AuthRateLimitMiddleware
AuthRateLimiter = AuthRateLimitMiddleware
