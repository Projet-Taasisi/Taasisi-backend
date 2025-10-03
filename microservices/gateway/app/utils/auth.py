"""
Authentication and authorization utilities for the API Gateway
"""
import httpx
import logging
from fastapi import Request, HTTPException, status, Depends
from typing import Dict, Any, Optional, List

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.auth")

async def verify_token(request: Request) -> Optional[Dict[str, Any]]:
    """
    Verify JWT token by forwarding to auth service
    Returns the decoded token payload if valid
    
    Args:
        request: The incoming request with Authorization header
        
    Returns:
        Dict containing user information if token is valid, None otherwise
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.AUTH_SERVICE_URL}/api/auth/verify-token",
                headers={"Authorization": auth_header},
                timeout=settings.AUTH_TIMEOUT
            )
            if response.status_code == 200:
                return response.json()
            return None
    except Exception as e:
        logger.error(f"Error verifying token: {e}")
        return None

async def get_current_user(request: Request) -> Dict[str, Any]:
    """
    Get the current authenticated user from the request
    Raises HTTPException if user is not authenticated
    
    Args:
        request: The incoming request
        
    Returns:
        Dict containing user information
        
    Raises:
        HTTPException: If user is not authenticated
    """
    user = await verify_token(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user

async def has_role(request: Request, required_roles: List[str]) -> bool:
    """
    Check if the current user has any of the required roles
    
    Args:
        request: The incoming request
        required_roles: List of roles to check
        
    Returns:
        True if user has any of the required roles, False otherwise
    """
    user = await verify_token(request)
    if not user:
        return False
    
    user_roles = user.get("roles", [])
    return any(role in required_roles for role in user_roles)

async def check_permission(request: Request, resource: str, action: str) -> bool:
    """
    Check if the current user has permission to perform an action on a resource
    
    Args:
        request: The incoming request
        resource: The resource to check permissions for
        action: The action to check (read, write, delete)
        
    Returns:
        True if user has permission, False otherwise
    """
    user = await verify_token(request)
    if not user:
        return False
    
    # Special case - Admin role has all permissions
    if "admin" in user.get("roles", []):
        return True
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.AUTH_SERVICE_URL}/api/auth/check-permission",
                json={
                    "user_id": user.get("id"),
                    "resource": resource,
                    "action": action
                },
                headers={"Authorization": request.headers.get("Authorization")},
                timeout=settings.AUTH_TIMEOUT
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("has_permission", False)
            return False
    except Exception as e:
        logger.error(f"Error checking permission: {e}")
        return False

def require_roles(roles: List[str]):
    """
    Dependency to require specific roles for an endpoint
    
    Args:
        roles: List of required roles (any one is sufficient)
        
    Returns:
        Dependency function that raises HTTPException if user doesn't have required roles
    """
    async def dependency(request: Request):
        if not await has_role(request, roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions"
            )
    return dependency

def require_permission(resource: str, action: str):
    """
    Dependency to require specific permission for an endpoint
    
    Args:
        resource: The resource to check permissions for
        action: The action to check (read, write, delete)
        
    Returns:
        Dependency function that raises HTTPException if user doesn't have required permission
    """
    async def dependency(request: Request):
        if not await check_permission(request, resource, action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"No permission to {action} on {resource}"
            )
    return dependency
