"""
Rate limiting utilities for API Gateway
"""
import logging
import time
from typing import Tuple
from fastapi import Request, HTTPException, status
from redis.asyncio import Redis
from app.config import settings


# Initialize logger
logger = logging.getLogger(__name__)


async def setup_rate_limiter(redis_url: str = "redis://localhost:6379"):
    """
    Initialize the rate limiter
    
    Args:
        redis_url: URL of the Redis server
    """
    if not settings.RATE_LIMIT_ENABLED:
        logger.info("Rate limiting is disabled")
        return
    
    try:
        # The Redis client is already initialized in cache.py
        # We just verify it exists
        if hasattr(settings, "REDIS_CLIENT") and settings.REDIS_CLIENT:
            # Test connection
            await settings.REDIS_CLIENT.ping()
            logger.info("Redis connection verified for rate limiting")
        else:
            # If not initialized yet, create a new connection
            redis_client = Redis.from_url(redis_url, decode_responses=True)
            settings.REDIS_CLIENT = redis_client
            await redis_client.ping()
            logger.info("Redis connection established for rate limiting")
    except Exception as e:
        logger.error(f"Failed to initialize rate limiter: {e}")


def parse_limit(limit: str) -> Tuple[int, int]:
    """
    Parse a rate limit string in the format "number/time_unit"
    
    Args:
        limit: Rate limit string
        
    Returns:
        Tuple of (number, seconds)
    """
    # Split the limit string
    parts = limit.split("/")
    
    # Parse the number
    number = int(parts[0])
    
    # Parse the time unit
    time_unit = parts[1]
    if time_unit == "second":
        seconds = 1
    elif time_unit == "minute":
        seconds = 60
    elif time_unit == "hour":
        seconds = 3600
    elif time_unit == "day":
        seconds = 86400
    else:
        # Default to seconds
        seconds = 1
    
    return number, seconds


def get_client_identifier(request: Request) -> str:
    """
    Get a unique identifier for the client
    
    Args:
        request: The request to identify
        
    Returns:
        Unique identifier for the client
    """
    # Get client IP
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0]
    else:
        ip = request.client.host
    
    # Get user agent
    user_agent = request.headers.get("User-Agent", "")
    
    # Get path
    path = request.url.path
    
    # Combine into a unique identifier
    return f"{ip}:{user_agent}:{path}"


class CustomRateLimiter:
    """Custom rate limiter with different limits for different paths using Redis"""
    
    def __init__(self):
        self.default_limit = settings.RATE_LIMIT_DEFAULT
        self.path_limits = {
            "/api/auth": settings.RATE_LIMIT_AUTH
        }
    
    def get_limit_for_path(self, path: str) -> str:
        """
        Get the rate limit for a specific path
        
        Args:
            path: The request path
            
        Returns:
            Rate limit string
        """
        # Check for path-specific limits
        for prefix, limit in self.path_limits.items():
            if path.startswith(prefix):
                return limit
        
        # Default limit
        return self.default_limit
    
    async def __call__(self, request: Request):
        """
        Apply rate limiting to the request using Redis for distributed rate limiting
        
        Args:
            request: The request to rate limit
            
        Raises:
            HTTPException: If rate limit is exceeded
        """
        if not settings.RATE_LIMIT_ENABLED or not hasattr(settings, "REDIS_CLIENT"):
            return
        
        # Get path and client identifier
        path = request.url.path
        client_id = get_client_identifier(request)
        
        # Get limit for this path
        limit_string = self.get_limit_for_path(path)
        
        # Parse the limit
        number, seconds = parse_limit(limit_string)
        
        # Create a unique key for this client and path
        redis_key = f"ratelimit:{client_id}:{path}"
        
        try:
            # Use Redis to manage rate limiting with pipeline for atomicity
            async with settings.REDIS_CLIENT.pipeline() as pipe:
                # Get current count
                count = await settings.REDIS_CLIENT.get(redis_key)
                count = int(count) if count else 0
                
                # Check if limit exceeded
                if count >= number:
                    # Log the rate limit exceeded
                    logger.warning(f"Rate limit exceeded for {path} by {client_id}")
                    
                    # Get TTL (time-to-live) of the key
                    ttl = await settings.REDIS_CLIENT.ttl(redis_key)
                    if ttl < 0:
                        ttl = 0
                    
                    # Raise HTTP exception
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail={
                            "message": f"Rate limit exceeded: {limit_string}",
                            "retry_after": ttl
                        }
                    )
                
                # Increment the counter and set expiry if it's a new key
                await pipe.incr(redis_key).expire(redis_key, seconds).execute()
                
        except Exception as e:
            # Log the error but don't block the request if rate limiting fails
            logger.error(f"Rate limiting error: {e}")
            # If Redis is down, we should still allow the request to proceed
            return


# Create an instance of the custom rate limiter
rate_limiter = CustomRateLimiter()
