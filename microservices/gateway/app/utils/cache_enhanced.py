"""
Enhanced caching utilities for the API Gateway
"""
import json
import hashlib
import logging
from typing import Any, Optional, Dict, Callable
from functools import wraps
import redis.asyncio as redis
from fastapi import Request

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.cache")

# Global Redis client
_redis_client: Optional[redis.Redis] = None

async def get_redis_client() -> redis.Redis:
    """Get or create Redis client"""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_keepalive=True,
            socket_keepalive_options={},
            health_check_interval=30
        )
    return _redis_client

async def close_redis_client():
    """Close Redis client"""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None

def generate_cache_key(prefix: str, *args, **kwargs) -> str:
    """Generate a cache key from arguments"""
    # Create a string representation of all arguments
    key_data = f"{prefix}:{':'.join(str(arg) for arg in args)}"
    if kwargs:
        sorted_kwargs = sorted(kwargs.items())
        key_data += f":{':'.join(f'{k}={v}' for k, v in sorted_kwargs)}"
    
    # Hash the key if it's too long
    if len(key_data) > 200:
        key_hash = hashlib.md5(key_data.encode()).hexdigest()
        return f"{prefix}:hash:{key_hash}"
    
    return key_data

async def cache_get(key: str) -> Optional[Any]:
    """Get value from cache"""
    try:
        client = await get_redis_client()
        value = await client.get(key)
        if value:
            return json.loads(value)
        return None
    except Exception as e:
        logger.warning(f"Cache get error for key {key}: {e}")
        return None

async def cache_set(key: str, value: Any, ttl: int = None) -> bool:
    """Set value in cache"""
    try:
        client = await get_redis_client()
        ttl = ttl or settings.CACHE_TTL_SECONDS
        serialized_value = json.dumps(value, default=str)
        await client.setex(key, ttl, serialized_value)
        return True
    except Exception as e:
        logger.warning(f"Cache set error for key {key}: {e}")
        return False

async def cache_delete(key: str) -> bool:
    """Delete value from cache"""
    try:
        client = await get_redis_client()
        await client.delete(key)
        return True
    except Exception as e:
        logger.warning(f"Cache delete error for key {key}: {e}")
        return False

async def cache_delete_pattern(pattern: str) -> int:
    """Delete all keys matching pattern"""
    try:
        client = await get_redis_client()
        keys = await client.keys(pattern)
        if keys:
            return await client.delete(*keys)
        return 0
    except Exception as e:
        logger.warning(f"Cache delete pattern error for {pattern}: {e}")
        return 0

def cache_response_enhanced(
    ttl: int = None,
    key_prefix: str = "gateway",
    include_user: bool = False,
    include_tenant: bool = False
):
    """
    Enhanced decorator to cache API responses
    
    Args:
        ttl: Time to live in seconds
        key_prefix: Prefix for cache key
        include_user: Include user ID in cache key
        include_tenant: Include tenant ID in cache key
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Skip caching if disabled
            if not settings.CACHE_ENABLED:
                return await func(*args, **kwargs)
            
            # Extract request from arguments
            request = None
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            
            # Build cache key components
            key_parts = [func.__name__]
            
            # Add user ID if requested
            if include_user and request:
                user_id = getattr(request.state, 'user_id', None)
                if user_id:
                    key_parts.append(f"user:{user_id}")
            
            # Add tenant ID if requested
            if include_tenant and request:
                tenant_id = getattr(request.state, 'tenant_id', None)
                if tenant_id:
                    key_parts.append(f"tenant:{tenant_id}")
            
            # Add function arguments
            if args:
                key_parts.extend(str(arg) for arg in args if not isinstance(arg, Request))
            if kwargs:
                key_parts.extend(f"{k}:{v}" for k, v in sorted(kwargs.items()))
            
            # Generate cache key
            cache_key = generate_cache_key(key_prefix, *key_parts)
            
            # Try to get from cache
            cached_result = await cache_get(cache_key)
            if cached_result is not None:
                logger.debug(f"Cache hit for key: {cache_key}")
                return cached_result
            
            # Execute function and cache result
            result = await func(*args, **kwargs)
            await cache_set(cache_key, result, ttl)
            logger.debug(f"Cache set for key: {cache_key}")
            
            return result
        
        return wrapper
    return decorator

async def invalidate_user_cache(user_id: str):
    """Invalidate all cache entries for a specific user"""
    pattern = f"*:user:{user_id}:*"
    deleted = await cache_delete_pattern(pattern)
    logger.info(f"Invalidated {deleted} cache entries for user {user_id}")

async def invalidate_tenant_cache(tenant_id: str):
    """Invalidate all cache entries for a specific tenant"""
    pattern = f"*:tenant:{tenant_id}:*"
    deleted = await cache_delete_pattern(pattern)
    logger.info(f"Invalidated {deleted} cache entries for tenant {tenant_id}")

async def get_cache_stats() -> Dict[str, Any]:
    """Get cache statistics"""
    try:
        client = await get_redis_client()
        info = await client.info()
        return {
            "connected_clients": info.get("connected_clients", 0),
            "used_memory": info.get("used_memory_human", "0B"),
            "keyspace_hits": info.get("keyspace_hits", 0),
            "keyspace_misses": info.get("keyspace_misses", 0),
            "total_commands_processed": info.get("total_commands_processed", 0)
        }
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}")
        return {"error": str(e)}
