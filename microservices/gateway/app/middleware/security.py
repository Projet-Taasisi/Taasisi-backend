"""
Security middleware for the API Gateway
"""
import time
import uuid
import json
from fastapi import FastAPI, Request, Response
from typing import Callable, Dict, Optional
import logging

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.security")

# Security headers will be added using FastAPI middleware decorator

# Rate limiting will be handled using FastAPI middleware decorator
# Simple in-memory rate limiting implementation
clients: Dict[str, Dict[str, float]] = {}  # Global dictionary to track client requests

def _get_client_id(request: Request) -> str:
    # Get client IP
    client_ip = request.client.host if request.client else "unknown"
    
    # Use user ID if authenticated
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return f"{user_id}@{client_ip}"
    
    return client_ip

def _is_rate_limited(client_id: str, rate_limit: int, window_size: int) -> bool:
    now = time.time()
    
    # Initialize client tracking if needed
    if client_id not in clients:
        clients[client_id] = {"count": 0, "window_start": now}
        return False
    
    client_data = clients[client_id]
    
    # Reset window if needed
    if now - client_data["window_start"] > window_size:
        client_data["count"] = 0
        client_data["window_start"] = now
        return False
    
    # Check if rate limit exceeded
    return client_data["count"] >= rate_limit

def _increment_request_count(client_id: str) -> None:
    clients[client_id]["count"] += 1

# RequestID middleware will be handled using FastAPI middleware decorator

def setup_security_middleware(app: FastAPI):
    """
    Set up all security-related middleware using FastAPI middleware system
    
    Args:
        app: FastAPI application
    """
    # Add request ID middleware
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        # Generate request ID
        request_id = str(uuid.uuid4())
        
        # Store in request state
        request.state.request_id = request_id
        
        # Process request
        response = await call_next(request)
        
        # Add request ID header
        response.headers["X-Request-ID"] = request_id
        
        return response
    
    # Add security headers middleware
    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        
        # Add security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        
        return response
    
    # Add rate limiting middleware if enabled
    if settings.RATE_LIMIT_ENABLED:
        @app.middleware("http")
        async def rate_limit_middleware(request: Request, call_next):
            # Parse rate limit from settings (format: "100/minute")
            rate_limit_str = settings.RATE_LIMIT_DEFAULT
            if "/" in rate_limit_str:
                rate_limit = int(rate_limit_str.split("/")[0])
            else:
                rate_limit = 100
            
            window_size = 60  # 60 seconds = 1 minute
            
            client_id = _get_client_id(request)
            
            # Check rate limit
            if _is_rate_limited(client_id, rate_limit, window_size):
                logger.warning(f"Rate limit exceeded for client {client_id}")
                return Response(
                    content=json.dumps({
                        "detail": "Rate limit exceeded. Please try again later.",
                        "retry_after": window_size
                    }),
                    status_code=429,
                    media_type="application/json",
                    headers={"Retry-After": str(window_size)}
                )
            
            # Increment request count
            _increment_request_count(client_id)
            
            # Process request
            return await call_next(request)
    
    logger.info("Security middleware configured using FastAPI middleware system")
