"""
Main proxy routing for the API Gateway
"""

from fastapi import (
    APIRouter,
    Request,
    Depends,
    HTTPException,
    status,
    WebSocket,
    WebSocketDisconnect,
)
from typing import Dict, Any, List
import asyncio
import logging
import websockets

from app.utils.proxy import route_to_service, validate_service_name
from app.utils.auth import verify_token, get_current_user, require_roles
from app.utils.rate_limit import rate_limiter
from app.utils.cache import cache_response
from app.config import settings

logger = logging.getLogger("api-gateway.proxy")

router = APIRouter()


@router.api_route(
    "/{service}/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
)
async def proxy_request(service: str, path: str, request: Request):
    """
    Main proxy endpoint that routes requests to appropriate microservices

    Args:
        service: The service to route to
        path: The path within the service
        request: The incoming request

    Returns:
        Response from the microservice
    """
    # Apply rate limiting
    await rate_limiter(request)

    # Handle preflight requests
    if request.method == "OPTIONS":
        return {}

    # Forward the request to the appropriate service
    return await route_to_service(service, path, request)


@router.websocket("/{service}/{path:path}")
async def proxy_websocket(service: str, path: str, websocket: WebSocket):
    """
    Proxy WebSocket connections to microservices
    """
    if not validate_service_name(service):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    if service not in settings.SERVICE_REGISTRY:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Construct target WS URL
    target_base = (
        settings.SERVICE_REGISTRY[service]
        .replace("http://", "ws://")
        .replace("https://", "wss://")
    )

    # Special handling for monitoring alias
    if service == "monitoring" and not path.startswith("api/monitoring"):
        target_url = f"{target_base}/api/monitoring/{path}"
    else:
        target_url = f"{target_base}/{path}"

    await websocket.accept()

    try:
        import websockets

        async with websockets.connect(target_url) as target_ws:
            # Bidirectional relay
            async def relay_to_target():
                async for message in websocket.iter_text():
                    await target_ws.send(message)

            async def relay_to_client():
                async for message in target_ws:
                    await websocket.send_text(message)

            await asyncio.gather(relay_to_target(), relay_to_client())

    except Exception as e:
        logger.error(f"WebSocket proxy error: {str(e)}")
        try:
            await websocket.close()
        except:
            pass


@router.get("/", include_in_schema=False)
async def api_root():
    """
    Root endpoint for the API
    """
    return {
        "message": "École - API Gateway",
        "version": settings.API_VERSION,
        "documentation": "/api/docs",
        "services": list(settings.PUBLIC_SERVICES.keys()),
    }


@router.get("/services", summary="List available services")
async def list_services(request: Request):
    """
    List all available services and their endpoints
    """
    # Check if user is authenticated for detailed service info
    user = await verify_token(request)

    if user:
        # Return detailed service info for authenticated users
        return {
            "services": settings.SERVICE_ENDPOINTS,
            "user": {
                "id": user.get("id"),
                "username": user.get("username"),
                "roles": user.get("roles", []),
            },
        }
    else:
        # Return basic service info for anonymous users
        return {
            "services": {k: v.get("name") for k, v in settings.PUBLIC_SERVICES.items()},
            "message": "Authenticate for detailed service information",
        }


@router.get("/me", summary="Get current user information")
@cache_response  # Cache using default TTL
async def get_me(user: Dict[str, Any] = Depends(get_current_user)):
    """
    Get information about the currently authenticated user
    """
    return {
        "user": user,
        "permissions": await route_to_service(
            service="auth",
            path="api/auth/permissions",
            request=Request,
            modify_headers={"Authorization": f"Bearer {user.get('token')}"},
        ),
    }


@router.get("/admin/services/health", summary="Check health of all services")
@cache_response  # Cache using default TTL
async def services_health(_: Dict[str, Any] = Depends(require_roles(["admin"]))):
    """
    Check the health of all registered services
    Requires admin role
    """
    service_statuses = {}

    for service_name in settings.SERVICE_REGISTRY:
        try:
            # Make health check request to each service
            result = await route_to_service(
                service=service_name,
                path="health",
                request=Request,
                timeout=2.0,  # Short timeout for health checks
            )

            service_statuses[service_name] = {"status": "online", "details": result}
        except Exception as e:
            service_statuses[service_name] = {"status": "offline", "error": str(e)}

    return {
        "gateway": {"status": "online", "version": settings.API_VERSION},
        "services": service_statuses,
    }
