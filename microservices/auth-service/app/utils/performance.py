"""
Utilitaires de performance pour le service auth
Cache intelligent, connection pooling et optimisations spécialisées pour l'authentification
"""

import asyncio
import hashlib
import json
import logging
import time
from functools import wraps
from typing import Any, Dict, List, Optional, Union, Callable
import httpx
import redis.asyncio as aioredis
from collections import defaultdict
import os

logger = logging.getLogger(__name__)

# Configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/5")
CACHE_TTL = int(os.getenv("CACHE_TTL", "300"))  # 5 minutes par défaut
HTTP_TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "30"))

# Clients globaux
redis_client: Optional[aioredis.Redis] = None
http_client: Optional[httpx.AsyncClient] = None

# Cache local de fallback
local_cache: Dict[str, Dict[str, Any]] = {}
cache_stats = {
    "hits": 0,
    "misses": 0,
    "errors": 0,
    "local_hits": 0
}


class AuthCacheManager:
    """Gestionnaire de cache spécialisé pour l'authentification"""
    
    def __init__(self):
        self.redis_available = False
    
    def _generate_cache_key(self, prefix: str, *args, **kwargs) -> str:
        """Génère une clé de cache déterministe"""
        # Créer une représentation stable des arguments
        key_data = {
            "args": args,
            "kwargs": sorted(kwargs.items()) if kwargs else {}
        }
        
        # Hasher pour une clé courte et unique
        key_string = json.dumps(key_data, sort_keys=True, default=str)
        key_hash = hashlib.md5(key_string.encode()).hexdigest()[:16]
        
        return f"auth_cache:{prefix}:{key_hash}"
    
    async def get(self, key: str) -> Optional[Any]:
        """Récupère une valeur du cache"""
        try:
            # Essayer Redis d'abord
            if redis_client and self.redis_available:
                value = await redis_client.get(key)
                if value is not None:
                    cache_stats["hits"] += 1
                    return json.loads(value)
            
            # Fallback vers cache local
            if key in local_cache:
                entry = local_cache[key]
                if entry["expires"] > time.time():
                    cache_stats["local_hits"] += 1
                    return entry["value"]
                else:
                    # Nettoyer l'entrée expirée
                    del local_cache[key]
            
            cache_stats["misses"] += 1
            return None
            
        except Exception as e:
            logger.warning(f"Erreur lecture cache auth {key}: {e}")
            cache_stats["errors"] += 1
            return None
    
    async def set(self, key: str, value: Any, ttl: int = CACHE_TTL) -> bool:
        """Stocke une valeur dans le cache"""
        try:
            serialized_value = json.dumps(value, default=str)
            
            # Essayer Redis d'abord
            if redis_client and self.redis_available:
                await redis_client.setex(key, ttl, serialized_value)
            
            # Toujours stocker dans le cache local comme fallback
            local_cache[key] = {
                "value": value,
                "expires": time.time() + ttl
            }
            
            return True
            
        except Exception as e:
            logger.warning(f"Erreur écriture cache auth {key}: {e}")
            cache_stats["errors"] += 1
            return False
    
    async def delete(self, key: str) -> bool:
        """Supprime une clé du cache"""
        try:
            # Supprimer de Redis
            if redis_client and self.redis_available:
                await redis_client.delete(key)
            
            # Supprimer du cache local
            if key in local_cache:
                del local_cache[key]
            
            return True
            
        except Exception as e:
            logger.warning(f"Erreur suppression cache auth {key}: {e}")
            return False
    
    async def invalidate_user_cache(self, user_id: str) -> int:
        """Invalide tout le cache pour un utilisateur spécifique"""
        pattern = f"auth_cache:*user_{user_id}*"
        count = 0
        
        try:
            # Invalider dans Redis
            if redis_client and self.redis_available:
                keys = await redis_client.keys(pattern)
                if keys:
                    count += await redis_client.delete(*keys)
            
            # Invalider dans le cache local
            keys_to_delete = [k for k in local_cache.keys() if f"user_{user_id}" in k]
            for key in keys_to_delete:
                del local_cache[key]
                count += 1
            
            logger.info(f"Invalidé {count} clés de cache pour l'utilisateur: {user_id}")
            return count
            
        except Exception as e:
            logger.error(f"Erreur invalidation cache utilisateur {user_id}: {e}")
            return 0
    
    async def invalidate_token_cache(self, token_prefix: str) -> int:
        """Invalide le cache des tokens"""
        pattern = f"auth_cache:*token_{token_prefix}*"
        count = 0
        
        try:
            # Invalider dans Redis
            if redis_client and self.redis_available:
                keys = await redis_client.keys(pattern)
                if keys:
                    count += await redis_client.delete(*keys)
            
            # Invalider dans le cache local
            keys_to_delete = [k for k in local_cache.keys() if f"token_{token_prefix}" in k]
            for key in keys_to_delete:
                del local_cache[key]
                count += 1
            
            return count
            
        except Exception as e:
            logger.error(f"Erreur invalidation cache token: {e}")
            return 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques du cache"""
        total_requests = cache_stats["hits"] + cache_stats["misses"]
        hit_rate = (cache_stats["hits"] / total_requests * 100) if total_requests > 0 else 0
        
        return {
            **cache_stats,
            "hit_rate_percent": round(hit_rate, 2),
            "local_cache_size": len(local_cache),
            "redis_available": self.redis_available
        }


# Instance globale du gestionnaire de cache
auth_cache_manager = AuthCacheManager()


def cache_auth_result(prefix: str, ttl: int = CACHE_TTL):
    """Décorateur pour mettre en cache le résultat d'une fonction d'authentification"""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Générer la clé de cache
            cache_key = auth_cache_manager._generate_cache_key(prefix, *args, **kwargs)
            
            # Essayer de récupérer depuis le cache
            cached_result = await auth_cache_manager.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Exécuter la fonction et mettre en cache
            result = await func(*args, **kwargs)
            await auth_cache_manager.set(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator


def auth_performance_monitor(func: Callable):
    """Décorateur pour monitorer les performances des fonctions d'authentification"""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = await func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            # Logger les opérations lentes
            if execution_time > 1.0:
                logger.warning(f"Opération auth lente {func.__name__}: {execution_time:.3f}s")
            else:
                logger.debug(f"Performance auth {func.__name__}: {execution_time:.3f}s")
            
            return result
            
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"Erreur auth {func.__name__} après {execution_time:.3f}s: {e}")
            raise
    return wrapper


class AuthHTTPClientManager:
    """Gestionnaire de client HTTP spécialisé pour l'authentification"""
    
    @staticmethod
    def get_client() -> httpx.AsyncClient:
        """Retourne le client HTTP partagé pour l'auth"""
        global http_client
        if http_client is None:
            http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(HTTP_TIMEOUT),
                limits=httpx.Limits(
                    max_keepalive_connections=10,
                    max_connections=50,
                    keepalive_expiry=30
                ),
                headers={
                    "User-Agent": "Auth-Service/1.0",
                    "Accept": "application/json"
                }
            )
        return http_client


class AuthDatabaseOptimizer:
    """Optimisations pour les requêtes de base de données d'authentification"""
    
    @staticmethod
    async def batch_user_queries(user_ids: List[str], session) -> Dict[str, Any]:
        """Exécute des requêtes utilisateur en batch"""
        try:
            # Exemple d'optimisation pour récupérer plusieurs utilisateurs
            from ..models.user import Utilisateur
            from sqlalchemy import select
            
            query = select(Utilisateur).where(Utilisateur.id.in_(user_ids))
            result = await session.execute(query)
            users = result.scalars().all()
            
            # Retourner un dictionnaire pour un accès rapide
            return {user.id: user for user in users}
            
        except Exception as e:
            logger.error(f"Erreur batch user queries: {e}")
            return {}
    
    @staticmethod
    def optimize_user_search_query(base_query, filters: Dict[str, Any], limit: int = 50):
        """Optimise une requête de recherche d'utilisateurs"""
        query = base_query
        
        # Ajouter les filtres de manière optimisée
        for field, value in filters.items():
            if value is not None:
                if field == "email":
                    query = query.filter(Utilisateur.email.ilike(f"%{value}%"))
                elif field == "username":
                    query = query.filter(Utilisateur.nom_utilisateur.ilike(f"%{value}%"))
                elif field == "role":
                    query = query.filter(Utilisateur.roles.contains([value]))
        
        # Limiter les résultats et ordonner
        query = query.order_by(Utilisateur.date_creation.desc()).limit(limit)
        
        return query


class SessionManager:
    """Gestionnaire de sessions utilisateur"""
    
    @staticmethod
    async def create_user_session(user_id: str, session_data: Dict[str, Any]) -> str:
        """Crée une session utilisateur"""
        session_id = f"session_{user_id}_{int(time.time())}"
        session_key = f"auth_cache:session:{session_id}"
        
        await auth_cache_manager.set(session_key, session_data, ttl=3600)  # 1 heure
        return session_id
    
    @staticmethod
    async def get_user_session(session_id: str) -> Optional[Dict[str, Any]]:
        """Récupère une session utilisateur"""
        session_key = f"auth_cache:session:{session_id}"
        return await auth_cache_manager.get(session_key)
    
    @staticmethod
    async def invalidate_user_sessions(user_id: str) -> int:
        """Invalide toutes les sessions d'un utilisateur"""
        pattern = f"auth_cache:session:session_{user_id}_*"
        
        count = 0
        try:
            if redis_client and auth_cache_manager.redis_available:
                keys = await redis_client.keys(pattern)
                if keys:
                    count = await redis_client.delete(*keys)
            
            # Nettoyer le cache local
            keys_to_delete = [k for k in local_cache.keys() if f"session_{user_id}_" in k]
            for key in keys_to_delete:
                del local_cache[key]
                count += 1
            
            return count
            
        except Exception as e:
            logger.error(f"Erreur invalidation sessions utilisateur {user_id}: {e}")
            return 0


async def init_auth_performance_optimizations():
    """Initialise les optimisations de performance pour l'auth"""
    global redis_client
    
    try:
        # Initialiser Redis
        redis_client = aioredis.from_url(
            REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5
        )
        await redis_client.ping()
        auth_cache_manager.redis_available = True
        logger.info("Redis connecté pour les optimisations de performance auth")
        
    except Exception as e:
        logger.warning(f"Redis non disponible pour auth, utilisation du cache local: {e}")
        auth_cache_manager.redis_available = False
    
    # Initialiser le client HTTP
    AuthHTTPClientManager.get_client()
    logger.info("Optimisations de performance auth initialisées")


async def cleanup_auth_performance_resources():
    """Nettoie les ressources de performance auth"""
    global redis_client, http_client
    
    # Fermer Redis
    if redis_client:
        try:
            await redis_client.close()
            logger.info("Connexion Redis auth fermée")
        except Exception as e:
            logger.error(f"Erreur fermeture Redis auth: {e}")
        finally:
            redis_client = None
    
    # Fermer le client HTTP
    if http_client:
        try:
            await http_client.aclose()
            logger.info("Client HTTP auth fermé")
        except Exception as e:
            logger.error(f"Erreur fermeture client HTTP auth: {e}")
        finally:
            http_client = None
    
    # Nettoyer le cache local
    local_cache.clear()
    logger.info("Ressources de performance auth nettoyées")


async def get_auth_cache_stats() -> Dict[str, Any]:
    """Retourne les statistiques du cache auth"""
    return auth_cache_manager.get_stats()
