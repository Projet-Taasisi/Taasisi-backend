"""
Gestion du cache Redis pour le service d'authentification.

Ce module fournit:
- Une interface asynchrone avec Redis
- Des fonctions utilitaires pour manipuler le cache
- Support du caching tenant-aware
- Gestion des TTL et invalidation
"""

import json
import logging
from typing import Any, List, Optional, Set
import redis.asyncio as redis
import time

from app.core.config import settings

logger = logging.getLogger(__name__)

redis_client: Optional[redis.Redis] = None


async def init_redis_pool() -> redis.Redis:
    """
    Initialise la connexion au pool Redis.
    Cette fonction est appelée au démarrage de l'application.

    Returns:
        redis.Redis: Client Redis asynchrone
    """
    global redis_client
    start_time = time.time()

    try:
        redis_url = settings.REDIS_URL

        logger.info(
            f"Connecting to Redis at {redis_url}"
        )

        redis_client = redis.from_url(
            redis_url, encoding="utf-8", decode_responses=True
        )

        # Test de la connexion
        await redis_client.ping()

        duration = time.time() - start_time
        logger.info(
            f"Redis connection established in {duration:.4f}s",
            extra={"duration": duration},
        )
        return redis_client
    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"Failed to connect to Redis: {str(e)}",
            extra={"duration": duration, "error": str(e)},
        )
        raise


async def close_redis_pool():
    """
    Ferme proprement la connexion au pool Redis.
    Cette fonction est appelée lors de l'arrêt de l'application.
    """
    global redis_client
    if redis_client:
        logger.info("Closing Redis connection")
        await redis_client.close()
        redis_client = None


def get_redis() -> Optional[redis.Redis]:
    """
    Récupère l'instance de client Redis.

    Returns:
        redis.Redis: Client Redis global ou None si non initialisé
    """
    return redis_client


def get_tenant_key(tenant_id: str, key: str) -> str:
    """
    Génère une clé spécifique à un tenant pour le cache Redis.
    Format: {prefixe}:{tenant_id}:{clé}

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé de base

    Returns:
        str: Clé complète incluant le tenant
    """
    return f"{settings.REDIS_PREFIX}{tenant_id}:{key}"


async def cache_get(
    tenant_id: str, key: str, default: Any = None, use_json: bool = True
) -> Any:
    """
    Récupère une valeur du cache Redis.

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé à récupérer
        default (Any, optional): Valeur par défaut si la clé n'existe pas
        use_json (bool): Si True, tente de décoder la valeur en JSON

    Returns:
        Any: Valeur récupérée ou valeur par défaut
    """
    start_time = time.time()
    tenant_key = get_tenant_key(tenant_id, key)

    try:
        r = get_redis()
        if r is None:
            logger.warning("Redis client not initialized")
            return default
        value = await r.get(tenant_key)

        if value is None:
            logger.debug(
                f"Cache miss for {tenant_key}",
                extra={"tenant_id": tenant_id, "key": key},
            )
            return default

        if use_json and value:
            try:
                value = json.loads(value)
            except json.JSONDecodeError as e:
                logger.warning(
                    f"Failed to decode JSON from cache for {tenant_key}: {e}",
                    extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
                )
                return default

        logger.debug(
            f"Cache hit for {tenant_key}", extra={"tenant_id": tenant_id, "key": key}
        )
        return value
    except Exception as e:
        logger.error(
            f"Error getting from cache {tenant_key}: {str(e)}",
            extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
        )
        return default
    finally:
        duration = time.time() - start_time
        logger.debug(
            f"Cache get for {tenant_key} took {duration:.4f}s",
            extra={"tenant_id": tenant_id, "key": key, "duration": duration},
        )


async def cache_set(
    tenant_id: str,
    key: str,
    value: Any,
    ttl: int = 300,  # 5 minutes par défaut
    use_json: bool = True,
) -> bool:
    """
    Stocke une valeur dans le cache Redis.

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé à stocker
        value (Any): Valeur à stocker
        ttl (int): Durée de vie en secondes
        use_json (bool): Si True, encode la valeur en JSON

    Returns:
        bool: True si l'opération a réussi, False sinon
    """
    start_time = time.time()
    tenant_key = get_tenant_key(tenant_id, key)

    try:
        r = get_redis()
        if r is None:
            logger.warning("Redis client not initialized")
            return False

        if use_json and value is not None:
            try:
                value = json.dumps(value)
            except TypeError as e:
                logger.error(
                    f"Failed to encode value to JSON for {tenant_key}: {e}",
                    extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
                )
                return False

        await r.set(tenant_key, value, ex=ttl)

        logger.debug(
            f"Set cache for {tenant_key} with TTL {ttl}s",
            extra={"tenant_id": tenant_id, "key": key, "ttl": ttl},
        )
        return True
    except Exception as e:
        logger.error(
            f"Error setting cache {tenant_key}: {str(e)}",
            extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
        )
        return False
    finally:
        duration = time.time() - start_time
        logger.debug(
            f"Cache set for {tenant_key} took {duration:.4f}s",
            extra={"tenant_id": tenant_id, "key": key, "duration": duration},
        )


async def invalidate_cache_key(tenant_id: str, key: str) -> bool:
    """
    Invalide une clé spécifique du cache pour un tenant.

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé à invalider

    Returns:
        bool: True si l'opération a réussi, False sinon
    """
    start_time = time.time()
    tenant_key = get_tenant_key(tenant_id, key)

    try:
        r = get_redis()
        if r is None:
            logger.warning("Redis client not initialized")
            return False
        await r.delete(tenant_key)

        logger.debug(
            f"Invalidated cache key {tenant_key}",
            extra={"tenant_id": tenant_id, "key": key},
        )
        return True
    except Exception as e:
        logger.error(
            f"Error invalidating cache key {tenant_key}: {str(e)}",
            extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
        )
        return False
    finally:
        duration = time.time() - start_time
        logger.debug(
            f"Cache invalidation for {tenant_key} took {duration:.4f}s",
            extra={"tenant_id": tenant_id, "key": key, "duration": duration},
        )


async def invalidate_cache_pattern(tenant_id: str, pattern: str) -> List[str]:
    """
    Invalide toutes les clés correspondant à un pattern pour un tenant.

    Args:
        tenant_id (str): Identifiant du tenant
        pattern (str): Pattern de clé (ex: "user:*")

    Returns:
        List[str]: Liste des clés invalidées
    """
    start_time = time.time()
    tenant_pattern = get_tenant_key(tenant_id, pattern)

    try:
        r = get_redis()
        keys = await r.keys(tenant_pattern)

        if keys:
            await r.delete(*keys)

            logger.info(
                f"Invalidated {len(keys)} cache keys with pattern {tenant_pattern}",
                extra={"tenant_id": tenant_id, "pattern": pattern, "count": len(keys)},
            )
        return keys
    except Exception as e:
        logger.error(
            f"Error invalidating cache pattern {tenant_pattern}: {str(e)}",
            extra={"tenant_id": tenant_id, "pattern": pattern, "error": str(e)},
        )
        return []
    finally:
        duration = time.time() - start_time
        logger.debug(
            f"Cache pattern invalidation took {duration:.4f}s",
            extra={"tenant_id": tenant_id, "pattern": pattern, "duration": duration},
        )


async def invalidate_cache_for_tenant(tenant_id: str) -> int:
    """
    Invalide toutes les clés de cache pour un tenant spécifique.

    Args:
        tenant_id (str): Identifiant du tenant

    Returns:
        int: Nombre de clés invalidées
    """
    start_time = time.time()
    tenant_pattern = get_tenant_key(tenant_id, "*")

    try:
        r = get_redis()
        keys = await r.keys(tenant_pattern)

        if keys:
            await r.delete(*keys)

            logger.info(
                f"Invalidated all {len(keys)} cache keys for tenant {tenant_id}",
                extra={"tenant_id": tenant_id, "count": len(keys)},
            )

        return len(keys) if keys else 0
    except Exception as e:
        logger.error(
            f"Error invalidating cache for tenant {tenant_id}: {str(e)}",
            extra={"tenant_id": tenant_id, "error": str(e)},
        )
        return 0
    finally:
        duration = time.time() - start_time
        logger.debug(
            f"Cache invalidation for tenant {tenant_id} took {duration:.4f}s",
            extra={"tenant_id": tenant_id, "duration": duration},
        )


async def add_to_cache_set(
    tenant_id: str, key: str, *values: str, ttl: Optional[int] = 3600
) -> int:
    """
    Ajoute des valeurs à un ensemble Redis.

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé de l'ensemble
        values (str): Valeurs à ajouter
        ttl (Optional[int]): Durée de vie en secondes

    Returns:
        int: Nombre de valeurs ajoutées
    """
    if not values:
        return 0

    tenant_key = get_tenant_key(tenant_id, key)

    try:
        r = get_redis()
        count = await r.sadd(tenant_key, *values)

        if ttl is not None:
            await r.expire(tenant_key, ttl)

        logger.debug(
            f"Added {count} values to set {tenant_key}",
            extra={"tenant_id": tenant_id, "key": key, "count": count},
        )

        return count
    except Exception as e:
        logger.error(
            f"Error adding to cache set {tenant_key}: {str(e)}",
            extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
        )
        return 0


async def get_from_cache_set(tenant_id: str, key: str) -> Set[str]:
    """
    Récupère les valeurs d'un ensemble Redis.

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé de l'ensemble

    Returns:
        Set[str]: Ensemble des valeurs
    """
    tenant_key = get_tenant_key(tenant_id, key)

    try:
        r = get_redis()
        values = await r.smembers(tenant_key)

        logger.debug(
            f"Got {len(values)} values from set {tenant_key}",
            extra={"tenant_id": tenant_id, "key": key, "count": len(values)},
        )

        return values
    except Exception as e:
        logger.error(
            f"Error getting from cache set {tenant_key}: {str(e)}",
            extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
        )
        return set()


async def cache_increment(
    tenant_id: str, key: str, amount: int = 1, ttl: Optional[int] = None
) -> int:
    """
    Incrémente un compteur dans Redis.

    Args:
        tenant_id (str): Identifiant du tenant
        key (str): Clé du compteur
        amount (int): Valeur d'incrémentation
        ttl (Optional[int]): Durée de vie en secondes

    Returns:
        int: Nouvelle valeur du compteur
    """
    tenant_key = get_tenant_key(tenant_id, key)

    try:
        r = get_redis()
        if amount == 1:
            value = await r.incr(tenant_key)
        else:
            value = await r.incrby(tenant_key, amount)

        if ttl is not None:
            await r.expire(tenant_key, ttl)

        logger.debug(
            f"Incremented counter {tenant_key} by {amount} to {value}",
            extra={"tenant_id": tenant_id, "key": key, "value": value},
        )

        return value
    except Exception as e:
        logger.error(
            f"Error incrementing counter {tenant_key}: {str(e)}",
            extra={"tenant_id": tenant_id, "key": key, "error": str(e)},
        )
        return 0
