"""
Error handling middleware for the API Gateway
"""
import logging
import traceback
import time
import json
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from typing import Callable, Dict, Any
from pydantic import ValidationError

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.errors")

class ErrorHandlerMiddleware:
    """Middleware to handle errors globally using native ASGI approach"""
    
    def __init__(self, app):
        self.app = app
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            # If not HTTP, just pass through to the app
            await self.app(scope, receive, send)
            return
        
        # Create a request object from the scope
        request = Request(scope, receive=receive)
        request_id = str(time.time())  # Simplified ID generation
        
        # Create an error-handling wrapper for send
        async def handle_error(exc):
            # Log the error with stack trace
            logger.error(
                f"Unhandled error processing request {request_id}: {str(exc)}",
                exc_info=True
            )
            
            # Prepare error response
            error_detail = str(exc)
            status_code = 500
            
            # Handle validation errors from pydantic
            if isinstance(exc, ValidationError):
                logger.warning(f"Validation error: {exc}")
                status_code = 422
                error_detail = {
                    "detail": exc.errors(),
                    "message": "Validation error in request data"
                }
            
            # Include stack trace in debug mode
            debug_info = None
            if settings.DEBUG:
                debug_info = {
                    "traceback": traceback.format_exc(),
                    "exception_type": exc.__class__.__name__
                }
            
            # Construct response content
            content = {
                "detail": error_detail,
                "request_id": request_id,
                "debug": debug_info
            }
            
            # Send response headers
            await send({
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                ],
            })
            
            # Send response body
            body = json.dumps(content).encode("utf-8")
            await send({
                "type": "http.response.body",
                "body": body,
            })
        
        # Try to process the request
        try:
            await self.app(scope, receive, send)
        except Exception as exc:
            await handle_error(exc)

def add_exception_handlers(app: FastAPI):
    """
    Add exception handlers to the application
    
    Args:
        app: FastAPI application
    """
    # 404 Not Found handler
    @app.exception_handler(404)
    async def not_found_exception_handler(request: Request, exc: Exception):
        """Handle 404 Not Found errors"""
        logger.info(f"Not found: {request.url.path}")
        return JSONResponse(
            status_code=404,
            content={
                "detail": "The requested resource was not found",
                "path": request.url.path
            }
        )
    
    # Generic exception handler
    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        # Log the error
        logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
        
        # Include request ID if available
        request_id = getattr(request.state, "request_id", "unknown")
        
        # Add debugging info in development
        debug_info = None
        if settings.DEBUG:
            debug_info = {
                "traceback": traceback.format_exc(),
                "exception_type": exc.__class__.__name__
            }
        
        return JSONResponse(
            status_code=500,
            content={
                "detail": str(exc),
                "request_id": request_id,
                "debug": debug_info
            }
        )
    
    # ValidationError handler
    @app.exception_handler(ValidationError)
    async def validation_exception_handler(request: Request, exc: ValidationError):
        logger.warning(f"Validation error: {exc}")
        return JSONResponse(
            status_code=422,
            content={
                "detail": exc.errors(),
                "message": "Validation error in request data"
            }
        )

def setup_error_handlers(app: FastAPI):
    """
    Set up error handling middleware using FastAPI middleware system
    
    Args:
        app: FastAPI application
    """
    # Add exception handlers
    add_exception_handlers(app)
    
    # Add global error handler middleware
    @app.middleware("http")
    async def error_handler_middleware(request: Request, call_next):
        try:
            return await call_next(request)
        except ValidationError as e:
            # Handle validation errors from pydantic
            logger.warning(f"Validation error: {e}")
            return JSONResponse(
                status_code=422,
                content={
                    "detail": e.errors(),
                    "message": "Validation error in request data"
                }
            )
        except Exception as e:
            # Log the error with stack trace
            request_id = getattr(request.state, "request_id", str(time.time()))
            logger.error(
                f"Unhandled error processing request {request_id}: {str(e)}",
                exc_info=True
            )
            
            # Prepare error response
            error_detail = str(e)
            status_code = 500
            
            # Include stack trace in debug mode
            debug_info = None
            if settings.DEBUG:
                debug_info = {
                    "traceback": traceback.format_exc(),
                    "exception_type": e.__class__.__name__
                }
            
            return JSONResponse(
                status_code=status_code,
                content={
                    "detail": error_detail,
                    "request_id": request_id,
                    "debug": debug_info
                }
            )
    
    logger.info("Error handling middleware configured using FastAPI middleware system")
