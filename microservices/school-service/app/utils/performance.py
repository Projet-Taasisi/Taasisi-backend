"""
Utilitaires de performance pour le service school
Cache intelligent, connection pooling et optimisations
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
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/2")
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


class CacheManager:
    """Gestionnaire de cache intelligent avec Redis et fallback local"""
    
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
        
        return f"school_cache:{prefix}:{key_hash}"
    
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
            logger.warning(f"Erreur lecture cache {key}: {e}")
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
            logger.warning(f"Erreur écriture cache {key}: {e}")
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
            logger.warning(f"Erreur suppression cache {key}: {e}")
            return False
    
    async def invalidate_pattern(self, pattern: str) -> int:
        """Invalide toutes les clés correspondant au pattern"""
        count = 0
        try:
            # Invalider dans Redis
            if redis_client and self.redis_available:
                keys = await redis_client.keys(pattern)
                if keys:
                    count += await redis_client.delete(*keys)
            
            # Invalider dans le cache local
            keys_to_delete = [k for k in local_cache.keys() if pattern.replace("*", "") in k]
            for key in keys_to_delete:
                del local_cache[key]
                count += 1
            
            logger.info(f"Invalidé {count} clés pour le pattern: {pattern}")
            return count
            
        except Exception as e:
            logger.error(f"Erreur invalidation pattern {pattern}: {e}")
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
cache_manager = CacheManager()


def cache_result(prefix: str, ttl: int = CACHE_TTL):
    """Décorateur pour mettre en cache le résultat d'une fonction"""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Générer la clé de cache
            cache_key = cache_manager._generate_cache_key(prefix, *args, **kwargs)
            
            # Essayer de récupérer depuis le cache
            cached_result = await cache_manager.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Exécuter la fonction et mettre en cache
            result = await func(*args, **kwargs)
            await cache_manager.set(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator


def performance_monitor(func: Callable):
    """Décorateur pour monitorer les performances d'une fonction"""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = await func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            logger.info(f"Performance {func.__name__}: {execution_time:.3f}s")
            return result
            
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"Erreur {func.__name__} après {execution_time:.3f}s: {e}")
            raise
    return wrapper


class HTTPClientManager:
    """Gestionnaire de client HTTP avec connection pooling"""
    
    @staticmethod
    def get_client() -> httpx.AsyncClient:
        """Retourne le client HTTP partagé"""
        global http_client
        if http_client is None:
            http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(HTTP_TIMEOUT),
                limits=httpx.Limits(
                    max_keepalive_connections=20,
                    max_connections=100,
                    keepalive_expiry=30
                ),
                headers={
                    "User-Agent": "School-Service/1.0",
                    "Accept": "application/json"
                }
            )
        return http_client


class DatabaseOptimizer:
    """Optimisations pour les requêtes de base de données"""
    
    @staticmethod
    async def batch_execute(queries: List[str], session) -> List[Any]:
        """Exécute plusieurs requêtes en batch"""
        results = []
        try:
            for query in queries:
                result = await session.execute(query)
                results.append(result)
            await session.commit()
            return results
        except Exception as e:
            await session.rollback()
            logger.error(f"Erreur batch execute: {e}")
            raise
    
    @staticmethod
    def optimize_select_query(base_query, filters: Dict[str, Any], limit: int = 100):
        """Optimise une requête SELECT avec filtres"""
        query = base_query
        
        # Ajouter les filtres
        for field, value in filters.items():
            if value is not None:
                query = query.filter(getattr(query.column_descriptions[0]['type'], field) == value)
        
        # Limiter les résultats
        query = query.limit(limit)
        
        return query


async def init_performance_optimizations():
    """Initialise les optimisations de performance"""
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
        cache_manager.redis_available = True
        logger.info("Redis connecté pour les optimisations de performance")
        
    except Exception as e:
        logger.warning(f"Redis non disponible, utilisation du cache local: {e}")
        cache_manager.redis_available = False
    
    # Initialiser le client HTTP
    HTTPClientManager.get_client()
    logger.info("Optimisations de performance initialisées")


async def cleanup_performance_resources():
    """Nettoie les ressources de performance"""
    global redis_client, http_client
    
    # Fermer Redis
    if redis_client:
        try:
            await redis_client.close()
            logger.info("Connexion Redis fermée")
        except Exception as e:
            logger.error(f"Erreur fermeture Redis: {e}")
        finally:
            redis_client = None
    
    # Fermer le client HTTP
    if http_client:
        try:
            await http_client.aclose()
            logger.info("Client HTTP fermé")
        except Exception as e:
            logger.error(f"Erreur fermeture client HTTP: {e}")
        finally:
            http_client = None
    
    # Nettoyer le cache local
    local_cache.clear()
    logger.info("Ressources de performance nettoyées")


# Fonctions utilitaires pour l'invalidation de cache
async def invalidate_school_cache(school_id: int):
    """Invalide le cache pour une école spécifique"""
    pattern = f"school_cache:*school_{school_id}*"
    return await cache_manager.invalidate_pattern(pattern)


async def invalidate_student_cache(student_id: int):
    """Invalide le cache pour un élève spécifique"""
    pattern = f"school_cache:*student_{student_id}*"
    return await cache_manager.invalidate_pattern(pattern)


async def invalidate_class_cache(class_id: int):
    """Invalide le cache pour une classe spécifique"""
    pattern = f"school_cache:*class_{class_id}*"
    return await cache_manager.invalidate_pattern(pattern)


async def get_cache_stats() -> Dict[str, Any]:
    """Retourne les statistiques du cache"""
    return cache_manager.get_stats()
