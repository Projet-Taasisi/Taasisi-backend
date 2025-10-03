"""
Main middleware configuration for the API Gateway
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.middleware.security import setup_security_middleware
from app.middleware.logging import setup_logging_middleware
from app.middleware.error_handlers import setup_error_handlers

def configure_middleware(app: FastAPI):
    """
    Configure all middleware for the API Gateway
    
    Args:
        app: FastAPI application
    """
    # Add CORS middleware (This one still uses the standard approach)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Setup security middleware
    setup_security_middleware(app)
    
    # Setup logging middleware
    setup_logging_middleware(app)
    
    # Setup error handling middleware
    setup_error_handlers(app)
    
    # Log middleware configuration
    import logging
    logger = logging.getLogger("api-gateway")
    logger.info("Middleware configuration complete")
