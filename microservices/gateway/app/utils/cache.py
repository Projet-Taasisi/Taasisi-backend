"""
Caching utilities for API Gateway
"""
import logging
from typing import Any, Callable, Optional
from fastapi import Request, Response
from redis.asyncio import Redis
from pydantic import BaseModel

from app.config import settings

# Configure logger
logger = logging.getLogger(__name__)

class CacheSettings(BaseModel):
    """Settings for cache functionality"""
    expire: int = settings.CACHE_TTL_SECONDS
    namespace: Optional[str] = None
    key_builder: Optional[Callable] = None

def get_cache_key(request: Request):
    """
    Generate a cache key for the request
    
    Args:
        request: The request to generate a key for
        
    Returns:
        A string key for caching
    """
    # Generate key from path and query params
    path = request.url.path
    query_string = str(request.query_params)
    
    # Include tenant ID if present
    tenant_id = request.headers.get("X-Tenant-ID", "default")
    
    # Generate key
    cache_key = f"{tenant_id}:{path}:{query_string}"
    
    return cache_key

async def setup_cache(redis_url: str = "redis://localhost:6379"):
    """
    Initialize the cache backend
    
    Args:
        redis_url: URL of the Redis server
    """
    if not settings.CACHE_ENABLED:
        logger.info("Cache is disabled")
        return
    
    try:
        # Connect to Redis
        redis_client = Redis.from_url(redis_url, decode_responses=True)
        
        # Store the redis client in settings for later use
        settings.REDIS_CLIENT = redis_client
        
        # Verify connection
        await redis_client.ping()
        
        logger.info("Cache connection initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize cache: {e}")

def cache_key_builder(func, namespace: str = None):
    """Build a cache key from a function and its arguments"""
    async def wrapper(request: Request, *args, **kwargs):
        # Generate key from path and query params
        path = request.url.path
        query_string = str(request.query_params)
        
        # Include tenant ID if present
        tenant_id = request.headers.get("X-Tenant-ID", "default")
        
        # Generate key
        prefix = namespace or func.__module__ + "." + func.__name__
        key = f"cache:{prefix}:{tenant_id}:{path}:{query_string}"
        return key
    return wrapper

import json
from fastapi.responses import JSONResponse

def cache_response(func):
    """
    Decorator for caching API responses
    
    Args:
        func: The function to decorate
        
    Returns:
        Decorated function
    """
    if not settings.CACHE_ENABLED or not hasattr(settings, "REDIS_CLIENT"):
        # If cache is disabled or Redis client is not initialized, return the original function
        return func
    
    # Build the key function
    key_builder = cache_key_builder(func)
    
    async def wrapper(request: Request, *args, **kwargs):
        # Get cache key
        cache_key = await key_builder(request, *args, **kwargs)
        
        # Try to get from cache
        cached_data = await settings.REDIS_CLIENT.get(cache_key)
        if cached_data:
            logger.debug(f"Cache hit for {cache_key}")
            try:
                # Deserialize the cached data back to a Python object
                data = json.loads(cached_data)
                # Return a proper JSONResponse with the cached data
                return JSONResponse(content=data)
            except Exception as e:
                logger.error(f"Failed to deserialize cached response: {e}")
                # If deserialization fails, continue to execute the original function
        
        # Execute function
        response = await func(request, *args, **kwargs)
        
        # Store in cache - only cache JSON responses
        try:
            # Get the response content
            if hasattr(response, 'body'):
                # For Response objects
                response_data = response.body.decode('utf-8')
                try:
                    # Ensure it's valid JSON before caching
                    json_data = json.loads(response_data)
                    await settings.REDIS_CLIENT.set(
                        cache_key,
                        response_data,
                        ex=settings.CACHE_TTL_SECONDS
                    )
                    logger.debug(f"Cached response for {cache_key}")
                except json.JSONDecodeError:
                    logger.warning(f"Could not cache non-JSON response for {cache_key}")
            else:
                # For dictionary responses, which FastAPI will convert to JSONResponse
                await settings.REDIS_CLIENT.set(
                    cache_key,
                    json.dumps(response),
                    ex=settings.CACHE_TTL_SECONDS
                )
                logger.debug(f"Cached dictionary response for {cache_key}")
        except Exception as e:
            logger.error(f"Failed to cache response: {e}")
        
        return response
    
    return wrapper

async def invalidate_cache(key_pattern: str):
    """
    Invalidate cache entries matching a pattern
    
    Args:
        key_pattern: Pattern to match cache keys
    """
    if not settings.CACHE_ENABLED or not hasattr(settings, "REDIS_CLIENT"):
        return
    
    try:
        # Find keys matching the pattern
        pattern = f"cache:*{key_pattern}*"
        keys = await settings.REDIS_CLIENT.keys(pattern)
        
        # Delete matching keys
        if keys:
            await settings.REDIS_CLIENT.delete(*keys)
            logger.info(f"Invalidated {len(keys)} cache entries with pattern {key_pattern}")
    except Exception as e:
        logger.error(f"Failed to invalidate cache: {e}")

async def clear_service_cache(service: str):
    """
    Clear all cache entries for a specific service
    
    Args:
        service: Service name
    """
    await invalidate_cache(service)
    logger.info(f"Cleared cache for service: {service}")

async def clear_all_cache():
    """Clear all cache entries"""
    if not settings.CACHE_ENABLED or not hasattr(settings, "REDIS_CLIENT"):
        return
    
    try:
        # Find all cache keys
        keys = await settings.REDIS_CLIENT.keys("cache:*")
        
        # Delete all keys
        if keys:
            await settings.REDIS_CLIENT.delete(*keys)
            logger.info(f"Cleared all {len(keys)} cache entries")
    except Exception as e:
        logger.error(f"Failed to clear all cache: {e}")

