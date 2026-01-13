"""
Main application entry point for the API Gateway
"""

import logging
from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
import uvicorn

from app.config import settings
from app.middleware.middleware import configure_middleware
from app.utils.monitoring import setup_monitoring
from app.utils.cache import setup_cache
from app.utils.rate_limit import setup_rate_limiter
from app.api import proxy, admin

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("gateway.log")],
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    description="API Gateway for the School Management System",
    version=settings.API_VERSION,
    docs_url=None,  # Disable default docs
    redoc_url=None,  # Disable default redoc
    openapi_url=None,  # Disable default openapi
)

# Configure all middleware
configure_middleware(app)

# Setup monitoring
setup_monitoring(app)


# Include routers
app.include_router(proxy.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


# Custom OpenAPI endpoint
@app.get("/api/openapi.json", include_in_schema=False)
async def get_open_api_endpoint():
    """Generate custom OpenAPI schema"""
    return get_openapi(
        title=settings.APP_NAME,
        version=settings.API_VERSION,
        description="API Gateway for the School Management System",
        routes=app.routes,
    )


# Root-level OpenAPI endpoint for standard tooling compatibility
@app.get("/openapi.json", include_in_schema=False)
async def get_root_openapi():
    """Root-level OpenAPI schema for standard tooling compatibility"""
    return get_openapi(
        title=settings.APP_NAME,
        version=settings.API_VERSION,
        description="API Gateway for the School Management System",
        routes=app.routes,
    )


# Custom Swagger UI
@app.get("/api/docs", include_in_schema=False)
async def get_documentation():
    """Custom Swagger UI endpoint"""
    return get_swagger_ui_html(
        openapi_url="/api/openapi.json",
        title=f"{settings.APP_NAME} - API Documentation",
    )


# Custom Redoc
@app.get("/api/redoc", include_in_schema=False)
async def get_redoc():
    """Custom Redoc endpoint"""
    from fastapi.openapi.docs import get_redoc_html

    return get_redoc_html(
        openapi_url="/api/openapi.json", title=f"{settings.APP_NAME} - ReDoc"
    )


# Health check endpoint
@app.get("/health", include_in_schema=False)
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "version": settings.API_VERSION,
        "environment": settings.ENVIRONMENT,
    }


# Root endpoint redirect to API
@app.get("/", include_in_schema=False)
async def root_redirect():
    """Redirect root to API"""
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url="/api")


# Startup event
@app.on_event("startup")
async def startup_event():
    """Run on application startup"""
    logger.info(
        f"Starting API Gateway v{settings.API_VERSION} in {settings.ENVIRONMENT} mode"
    )

    # Initialize redis client for both cache and rate limiting
    redis_url = settings.REDIS_URL
    logger.info(f"Connecting to Redis at {redis_url}")

    # Initialize cache
    await setup_cache(redis_url=redis_url)

    # Initialize rate limiter
    await setup_rate_limiter(redis_url=redis_url)

    logger.info("API Gateway startup complete")


# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
    """Run on application shutdown"""
    logger.info("Shutting down API Gateway")

    # Perform cleanup tasks
    if hasattr(settings, "REDIS_CLIENT") and settings.REDIS_CLIENT:
        logger.info("Closing Redis connection")
        settings.REDIS_CLIENT.close()
        await settings.REDIS_CLIENT.wait_closed()

    # Close HTTP client
    from app.utils.proxy import close_http_client

    await close_http_client()

    logger.info("Cleanup complete")


# For direct execution
if __name__ == "__main__":
    uvicorn.run(
        "app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG
    )
