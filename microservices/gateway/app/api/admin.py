"""
Administrative endpoints for API Gateway management
"""
from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import Dict, Any, List
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response

from app.utils.auth import get_current_user, require_roles
from app.utils.cache import clear_service_cache, clear_all_cache
from app.config import settings

router = APIRouter(prefix="/admin", tags=["Administration"])

@router.get("/metrics", summary="Get Prometheus metrics")
async def metrics(
    _: Dict[str, Any] = Depends(require_roles(["admin"]))
):
    """
    Get Prometheus metrics for the API Gateway
    Requires admin role
    """
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )

@router.post("/cache/clear", summary="Clear all cache")
async def clear_cache(
    _: Dict[str, Any] = Depends(require_roles(["admin"]))
):
    """
    Clear all cache entries
    Requires admin role
    """
    await clear_all_cache()
    return {"message": "Cache cleared successfully"}

@router.post("/cache/clear/{service}", summary="Clear service cache")
async def clear_service_cache_endpoint(
    service: str,
    _: Dict[str, Any] = Depends(require_roles(["admin"]))
):
    """
    Clear cache entries for a specific service
    Requires admin role
    """
    if service not in settings.SERVICE_REGISTRY:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service '{service}' not found"
        )
    
    await clear_service_cache(service)
    return {"message": f"Cache for service '{service}' cleared successfully"}

@router.get("/config", summary="Get gateway configuration")
async def get_config(
    _: Dict[str, Any] = Depends(require_roles(["admin"]))
):
    """
    Get the current gateway configuration
    Requires admin role
    """
    # Return safe configuration values (not secrets)
    return {
        "app_name": settings.APP_NAME,
        "api_version": settings.API_VERSION,
        "environment": settings.ENVIRONMENT,
        "services": list(settings.SERVICE_REGISTRY.keys()),
        "cache_enabled": settings.CACHE_ENABLED,
        "cache_ttl_seconds": settings.CACHE_TTL_SECONDS,
        "rate_limit_enabled": settings.RATE_LIMIT_ENABLED,
        "rate_limit_default": settings.RATE_LIMIT_DEFAULT,
        "rate_limit_auth": settings.RATE_LIMIT_AUTH,
        "enable_metrics": settings.ENABLE_METRICS
    }

@router.get("/routes", summary="List all API routes")
async def list_routes(
    request: Request,
    _: Dict[str, Any] = Depends(require_roles(["admin"]))
):
    """
    List all registered API routes
    Requires admin role
    """
    app = request.app
    routes = []
    
    for route in app.routes:
        route_info = {
            "path": getattr(route, "path", ""),
            "name": getattr(route, "name", ""),
            "methods": getattr(route, "methods", [])
        }
        
        # Add endpoint details if available
        if hasattr(route, "endpoint") and hasattr(route.endpoint, "__doc__"):
            route_info["description"] = route.endpoint.__doc__
        
        routes.append(route_info)
    
    return {
        "total_routes": len(routes),
        "routes": routes
    }
