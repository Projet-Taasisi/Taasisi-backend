"""
Middleware de rate limiting pour le service de communication
Protection contre les attaques par déni de service et abus d'API
"""
import time
import json
from typing import Dict, Optional
from fastapi import Request, Response
from fastapi.responses import JSONResponse
import redis.asyncio as redis
import logging

logger = logging.getLogger(__name__)

class RateLimiter:
    """
    Rate limiter basé sur Redis avec fenêtre glissante
    """
    
    def __init__(self, redis_client: Optional[redis.Redis] = None):
        self.redis_client = redis_client
        self.fallback_storage: Dict[str, Dict] = {}  # Fallback en mémoire
    
    async def is_allowed(
        self, 
        key: str, 
        limit: int, 
        window: int = 60,
        burst_limit: Optional[int] = None
    ) -> tuple[bool, Dict[str, any]]:
        """
        Vérifie si une requête est autorisée selon les limites de taux
        
        Args:
            key: Clé unique pour identifier le client
            limit: Nombre maximum de requêtes par fenêtre
            window: Taille de la fenêtre en secondes
            burst_limit: Limite de rafale optionnelle
        
        Returns:
            (is_allowed, metadata) où metadata contient les informations de rate limiting
        """
        current_time = int(time.time())
        window_start = current_time - window
        
        try:
            if self.redis_client:
                return await self._check_redis(key, limit, window, window_start, current_time, burst_limit)
            else:
                return await self._check_memory(key, limit, window, window_start, current_time, burst_limit)
        except Exception as e:
            logger.error(f"Erreur rate limiting: {e}")
            # En cas d'erreur, autoriser la requête mais logger l'incident
            return True, {"error": "rate_limiter_error"}
    
    async def _check_redis(self, key: str, limit: int, window: int, window_start: int, current_time: int, burst_limit: Optional[int]) -> tuple[bool, Dict]:
        """Vérification avec Redis"""
        pipe = self.redis_client.pipeline()
        
        # Nettoyer les anciennes entrées
        pipe.zremrangebyscore(key, 0, window_start)
        
        # Compter les requêtes actuelles
        pipe.zcard(key)
        
        # Ajouter la requête actuelle
        pipe.zadd(key, {str(current_time): current_time})
        
        # Définir l'expiration
        pipe.expire(key, window)
        
        results = await pipe.execute()
        current_count = results[1] + 1  # +1 pour la requête actuelle
        
        # Vérifier la limite normale
        if current_count > limit:
            # Supprimer la requête ajoutée car elle est refusée
            await self.redis_client.zrem(key, str(current_time))
            
            return False, {
                "current_count": current_count - 1,
                "limit": limit,
                "window": window,
                "retry_after": window,
                "reset_time": current_time + window
            }
        
        # Vérifier la limite de rafale si définie
        if burst_limit and current_count > burst_limit:
            await self.redis_client.zrem(key, str(current_time))
            
            return False, {
                "current_count": current_count - 1,
                "limit": burst_limit,
                "window": window,
                "retry_after": 10,  # Retry plus court pour burst
                "reset_time": current_time + 10,
                "burst_limit_exceeded": True
            }
        
        return True, {
            "current_count": current_count,
            "limit": limit,
            "window": window,
            "remaining": limit - current_count,
            "reset_time": current_time + window
        }
    
    async def _check_memory(self, key: str, limit: int, window: int, window_start: int, current_time: int, burst_limit: Optional[int]) -> tuple[bool, Dict]:
        """Vérification avec stockage en mémoire (fallback)"""
        if key not in self.fallback_storage:
            self.fallback_storage[key] = {"requests": [], "created": current_time}
        
        client_data = self.fallback_storage[key]
        
        # Nettoyer les anciennes requêtes
        client_data["requests"] = [req_time for req_time in client_data["requests"] if req_time > window_start]
        
        current_count = len(client_data["requests"]) + 1
        
        if current_count > limit:
            return False, {
                "current_count": current_count - 1,
                "limit": limit,
                "window": window,
                "retry_after": window,
                "reset_time": current_time + window
            }
        
        if burst_limit and current_count > burst_limit:
            return False, {
                "current_count": current_count - 1,
                "limit": burst_limit,
                "window": window,
                "retry_after": 10,
                "reset_time": current_time + 10,
                "burst_limit_exceeded": True
            }
        
        # Ajouter la requête actuelle
        client_data["requests"].append(current_time)
        
        return True, {
            "current_count": current_count,
            "limit": limit,
            "window": window,
            "remaining": limit - current_count,
            "reset_time": current_time + window
        }

# Instance globale du rate limiter
rate_limiter = RateLimiter()

async def init_rate_limiter(redis_client: Optional[redis.Redis] = None):
    """Initialise le rate limiter avec un client Redis"""
    global rate_limiter
    rate_limiter = RateLimiter(redis_client)

def get_client_identifier(request: Request) -> str:
    """
    Génère un identifiant unique pour le client
    Utilise l'IP + User-Agent pour une identification plus précise
    """
    # Essayer d'obtenir l'IP réelle depuis les headers de proxy
    client_ip = (
        request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or
        request.headers.get("X-Real-IP") or
        request.client.host if request.client else "unknown"
    )
    
    # Ajouter l'user agent pour différencier les clients sur la même IP
    user_agent = request.headers.get("User-Agent", "unknown")[:50]  # Limiter la taille
    
    # Si utilisateur authentifié, utiliser son ID
    if hasattr(request.state, 'user_id') and request.state.user_id:
        return f"user:{request.state.user_id}"
    
    return f"ip:{client_ip}:ua:{hash(user_agent)}"

async def rate_limit_middleware(request: Request, call_next):
    """
    Middleware de rate limiting avec différentes limites selon le type d'endpoint
    """
    # Configuration des limites par type d'endpoint
    endpoint_limits = {
        "/api/notifications": {"limit": 100, "window": 60, "burst": 20},
        "/api/messages": {"limit": 50, "window": 60, "burst": 10},
        "/api/communiques": {"limit": 30, "window": 60, "burst": 5},
        "/health": {"limit": 1000, "window": 60},  # Plus permissif pour health check
        "default": {"limit": 60, "window": 60, "burst": 15}
    }
    
    # Déterminer la limite applicable
    path = request.url.path
    limit_config = endpoint_limits.get("default")
    
    for endpoint_pattern, config in endpoint_limits.items():
        if path.startswith(endpoint_pattern):
            limit_config = config
            break
    
    # Générer l'identifiant client
    client_id = get_client_identifier(request)
    
    # Vérifier les limites
    is_allowed, metadata = await rate_limiter.is_allowed(
        key=f"rate_limit:{client_id}:{path}",
        limit=limit_config["limit"],
        window=limit_config["window"],
        burst_limit=limit_config.get("burst")
    )
    
    if not is_allowed:
        # Construire la réponse d'erreur avec headers informatifs
        headers = {
            "X-RateLimit-Limit": str(limit_config["limit"]),
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": str(metadata.get("reset_time", 0)),
            "Retry-After": str(metadata.get("retry_after", 60))
        }
        
        error_detail = "Limite de taux dépassée. Veuillez réessayer plus tard."
        if metadata.get("burst_limit_exceeded"):
            error_detail = "Limite de rafale dépassée. Ralentissez vos requêtes."
        
        return JSONResponse(
            status_code=429,
            content={
                "detail": error_detail,
                "retry_after": metadata.get("retry_after", 60),
                "limit": limit_config["limit"],
                "window": limit_config["window"]
            },
            headers=headers
        )
    
    # Continuer le traitement
    response = await call_next(request)
    
    # Ajouter les headers de rate limiting à la réponse
    if not metadata.get("error"):
        response.headers["X-RateLimit-Limit"] = str(limit_config["limit"])
        response.headers["X-RateLimit-Remaining"] = str(metadata.get("remaining", 0))
        response.headers["X-RateLimit-Reset"] = str(metadata.get("reset_time", 0))
    
    return response
