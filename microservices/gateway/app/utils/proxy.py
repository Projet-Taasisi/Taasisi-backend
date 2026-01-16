"""
Proxy utilities for forwarding requests to microservices
"""

import httpx
import logging
import re
from fastapi import Request, HTTPException, status
from typing import Dict, Any, Optional
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.proxy")

# Global HTTP client with connection pooling
_http_client: Optional[httpx.AsyncClient] = None


async def get_http_client() -> httpx.AsyncClient:
    """Get or create a shared HTTP client with connection pooling"""
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
        )
    return _http_client


async def close_http_client():
    """Close the shared HTTP client"""
    global _http_client
    if _http_client:
        await _http_client.aclose()
        _http_client = None


def validate_service_name(service: str) -> bool:
    """Validate service name to prevent injection attacks"""
    # Only allow alphanumeric characters, hyphens, and underscores
    return bool(re.match(r"^[a-zA-Z0-9_-]+$", service))


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(httpx.RequestError),
)
async def forward_request(
    request: Request,
    target_url: str,
    timeout: float = None,
    modify_headers: Optional[Dict[str, str]] = None,
    modify_body: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Forward a request to a microservice and return the response

    Args:
        request: The original request to forward
        target_url: The target URL to forward the request to
        timeout: Request timeout in seconds (defaults to settings.DEFAULT_TIMEOUT)
        modify_headers: Additional headers to include or override
        modify_body: Additional body parameters to include or override

    Returns:
        The response from the microservice

    Raises:
        HTTPException: If there's an error with the request
    """
    if timeout is None:
        timeout = settings.DEFAULT_TIMEOUT

    try:
        # Get request body if any
        body = None
        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                body = await request.json()
                # Apply modifications to body if specified
                if modify_body:
                    body.update(modify_body)
            except Exception:
                # If request has no JSON body, continue with empty body
                pass

        # Forward headers
        headers = {
            key: value
            for key, value in request.headers.items()
            if key.lower() not in ["host", "content-length"]
        }

        # Apply modifications to headers if specified
        if modify_headers:
            headers.update(modify_headers)

        # Make request to service using shared client
        client = await get_http_client()
        response = await client.request(
            method=request.method,
            url=target_url,
            json=body,
            headers=headers,
            params=request.query_params,
            timeout=timeout,
        )

        # Check if response is successful
        if 400 <= response.status_code < 600:
            # Try to get error details from response
            try:
                error_detail = response.json()
                error_message = error_detail.get("detail", str(error_detail))
            except Exception:
                error_message = f"Error from service: {response.status_code}"

            # Log the error
            logger.error(
                f"Error from service {target_url}: {response.status_code} - {error_message}"
            )

            # Raise HTTP exception with original status code
            raise HTTPException(status_code=response.status_code, detail=error_message)

        # Return response from microservice
        try:
            return response.json()
        except Exception:
            # If response is not JSON, return text
            return {"message": response.text}

    except httpx.RequestError as e:
        logger.error(f"Error routing to {target_url}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service is unavailable: {str(e)}",
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            # Propagate HTTP exceptions
            raise

        logger.error(f"Unexpected error forwarding request to {target_url}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal gateway error: {str(e)}",
        )


async def route_to_service(
    service: str,
    path: str,
    request: Request,
    timeout: float = None,
    modify_headers: Optional[Dict[str, str]] = None,
    modify_body: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Route a request to a specific service and path

    Args:
        service: The service name to route to (must exist in SERVICE_REGISTRY)
        path: The path to route to within the service
        request: The original request to forward
        timeout: Request timeout in seconds
        modify_headers: Additional headers to include or override
        modify_body: Additional body parameters to include or override

    Returns:
        The response from the microservice

    Raises:
        HTTPException: If service doesn't exist or there's an error with the request
    """
    # Validate service name to prevent injection attacks
    if not validate_service_name(service):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid service name: {service}",
        )

    # Check if service exists in registry
    if service not in settings.SERVICE_REGISTRY:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service '{service}' not found",
        )

    # Get target URL
    # Special handling for monitoring alias to preserve the internal path structure
    if service == "monitoring" and not path.startswith("api/monitoring"):
        target_url = f"{settings.SERVICE_REGISTRY[service]}/api/monitoring/{path}"
    else:
        target_url = f"{settings.SERVICE_REGISTRY[service]}/{path}"

    # Forward the request
    return await forward_request(
        request=request,
        target_url=target_url,
        timeout=timeout,
        modify_headers=modify_headers,
        modify_body=modify_body,
    )
