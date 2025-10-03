"""
Dépendances communes pour les routes API du service de communication.
Inclut les fonctions pour:
- Vérification des autorisations (admin, enseignant, parent, etc.)
- Validation des données tenant-aware
- Récupération des contextes utilisateur
"""
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from typing import Optional, List, Dict, Any
import logging

from app.core.config import settings
from app.db.session import get_db
from app.utils.auth import decode_jwt_token, verify_api_key

logger = logging.getLogger(__name__)

X_API_KEY = APIKeyHeader(name="X-API-Key", auto_error=False)
X_TENANT_ID = APIKeyHeader(name="X-Tenant-ID", auto_error=False)

async def get_tenant_id(x_tenant_id: str = Depends(X_TENANT_ID)) -> str:
    """
    Récupère l'ID du tenant depuis l'en-tête HTTP
    """
    if not x_tenant_id:
        return settings.DEFAULT_TENANT_ID
    return x_tenant_id

async def get_current_user(
    token: str = Depends(verify_api_key),
    tenant_id: str = Depends(get_tenant_id)
) -> Dict[str, Any]:
    """
    Vérifie le token JWT et retourne les informations de l'utilisateur courant
    """
    try:
        payload = decode_jwt_token(token)
        if payload.get("tenant_id") != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tenant ID mismatch"
            )
        return payload
    except Exception as e:
        logger.error(f"Authentication error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

async def admin_only(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """
    Vérifie que l'utilisateur courant a le rôle d'administrateur
    """
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions, admin role required"
        )
    return current_user

async def teacher_only(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """
    Vérifie que l'utilisateur courant a le rôle d'enseignant
    """
    if current_user.get("role") != "enseignant":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions, teacher role required"
        )
    return current_user

async def parent_only(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """
    Vérifie que l'utilisateur courant a le rôle de parent
    """
    if current_user.get("role") != "parent":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions, parent role required"
        )
    return current_user

async def staff_only(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """
    Vérifie que l'utilisateur courant a un rôle du personnel (admin ou enseignant)
    """
    allowed_roles = ["admin", "enseignant"]
    if current_user.get("role") not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions, staff role required"
        )
    return current_user
