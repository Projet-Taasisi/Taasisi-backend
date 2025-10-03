"""
Logging middleware for the API Gateway
"""
import time
import uuid
import logging
from fastapi import FastAPI, Request

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.access")

# Classe LoggingMiddleware supprimée - remplacée par l'implémentation avec décorateur @app.middleware("http")

def setup_logging_middleware(app: FastAPI):
    """
    Set up all logging-related middleware using the FastAPI middleware system
    
    Args:
        app: FastAPI application
    """
    # Add main logging middleware
    @app.middleware("http")
    async def logging_middleware(request: Request, call_next):
        # Record request start time
        start_time = time.time()
        
        # Get request details
        method = request.method
        url = str(request.url)
        client_host = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("User-Agent", "unknown")
        request_id = str(uuid.uuid4())
        
        # Set request ID in state for other middleware
        request.state.request_id = request_id
        
        # Log the request
        logger.info(
            f"Request {request_id}: {method} {url} from {client_host} - {user_agent}"
        )
        
        # Process the request
        try:
            response = await call_next(request)
            
            # Calculate and log processing time
            process_time = time.time() - start_time
            logger.info(
                f"Response {request_id}: {method} {url} - {response.status_code} - {process_time:.4f}s"
            )
            
            # Add processing time header
            response.headers["X-Process-Time"] = str(process_time)
            response.headers["X-Request-ID"] = request_id
            
            return response
        except Exception as e:
            # Log the error
            process_time = time.time() - start_time
            logger.error(
                f"Error {request_id}: {method} {url} - {str(e)} - {process_time:.4f}s"
            )
            
            # Re-raise the exception to be handled by error middleware
            raise
    
    # Add audit logging middleware if enabled
    if settings.ENABLE_AUDIT_LOG:
        @app.middleware("http")
        async def audit_log_middleware(request: Request, call_next):
            # Skip non-sensitive paths
            path = request.url.path
            sensitive_paths = [
                "/api/auth/login",
                "/api/auth/register",
                "/api/auth/reset-password",
                "/api/admin",
            ]
            
            if not any(path.startswith(sensitive) for sensitive in sensitive_paths):
                return await call_next(request)
            
            # Get request details for sensitive paths
            method = request.method
            client_host = request.client.host if request.client else "unknown"
            user_agent = request.headers.get("User-Agent", "unknown")
            request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
            
            # Get user info if available
            user_id = "anonymous"
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                user_id = "authenticated-user"
            
            # Log the audit event for the request
            logger.info(
                f"AUDIT {request_id}: {user_id} from {client_host} - {method} {path}"
            )
            
            # Process the request
            response = await call_next(request)
            
            # Log the audit event for the response
            status_code = response.status_code
            logger.info(
                f"AUDIT {request_id}: {user_id} from {client_host} - {method} {path} - {status_code}"
            )
            
            return response
        
    logger.info("Logging middleware configured using FastAPI middleware system")
