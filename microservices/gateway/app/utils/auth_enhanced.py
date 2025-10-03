"""
Enhanced authentication utilities for the API Gateway
"""
import jwt
import logging
from fastapi import Request, HTTPException, status, Depends
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

from app.config import settings

# Configure logger
logger = logging.getLogger("api-gateway.auth")

class AuthenticationError(Exception):
    """Custom authentication error"""
    pass

class AuthorizationError(Exception):
    """Custom authorization error"""
    pass

async def verify_token_strict(request: Request) -> Dict[str, Any]:
    """
    Strictly verify JWT token and return user data
    
    Args:
        request: The incoming request
        
    Returns:
        User data from token
        
    Raises:
        HTTPException: If token is invalid or missing
    """
    # Get authorization header
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    # Extract token
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    token = auth_header[7:]  # Remove "Bearer " prefix
    
    try:
        # Decode and verify token
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM]
        )
        
        # Check token expiration
        exp = payload.get("exp")
        if exp and datetime.utcnow().timestamp() > exp:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        # Validate required fields
        required_fields = ["user_id", "username", "roles"]
        for field in required_fields:
            if field not in payload:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Token missing required field: {field}",
                    headers={"WWW-Authenticate": "Bearer"}
                )
        
        return payload
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"}
        )
    except jwt.InvalidTokenError as e:
        logger.warning(f"Invalid token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"}
        )

def require_roles_strict(required_roles: List[str]):
    """
    Dependency to require specific roles with strict validation
    
    Args:
        required_roles: List of required roles
        
    Returns:
        Dependency function
    """
    async def role_checker(user: Dict[str, Any] = Depends(verify_token_strict)) -> Dict[str, Any]:
        user_roles = user.get("roles", [])
        
        # Check if user has any of the required roles
        if not any(role in user_roles for role in required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required roles: {required_roles}"
            )
        
        return user
    
    return role_checker

async def get_current_user_strict(request: Request) -> Dict[str, Any]:
    """
    Get current authenticated user with strict validation
    
    Args:
        request: The incoming request
        
    Returns:
        User data
    """
    return await verify_token_strict(request)

def validate_tenant_access(user: Dict[str, Any], tenant_id: str) -> bool:
    """
    Validate if user has access to specific tenant
    
    Args:
        user: User data from token
        tenant_id: Tenant ID to validate
        
    Returns:
        True if user has access, False otherwise
    """
    # Super admin has access to all tenants
    if "SUPERADMIN" in user.get("roles", []):
        return True
    
    # Check if user belongs to the tenant
    user_tenant = user.get("tenant_id") or user.get("ecole_id")
    return str(user_tenant) == str(tenant_id)

async def require_tenant_access(request: Request, tenant_id: str) -> Dict[str, Any]:
    """
    Require tenant access for the current user
    
    Args:
        request: The incoming request
        tenant_id: Required tenant ID
        
    Returns:
        User data if access is granted
        
    Raises:
        HTTPException: If user doesn't have access to tenant
    """
    user = await verify_token_strict(request)
    
    if not validate_tenant_access(user, tenant_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied to tenant {tenant_id}"
        )
    
    return user
