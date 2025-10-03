"""
Module de sécurité renforcé pour le service de communication
Gestion stricte de l'authentification, autorisation et isolation multi-tenant
"""
import jwt
import httpx
from fastapi import HTTPException, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
import logging
import os
from functools import wraps

from .config import settings

logger = logging.getLogger(__name__)
security = HTTPBearer()

# Configuration JWT
JWT_SECRET = os.getenv("JWT_SECRET", "your-secret-key-here-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8001")

class SecurityError(Exception):
    """Exception personnalisée pour les erreurs de sécurité"""
    pass

async def verify_token_strict(request: Request) -> Dict[str, Any]:
    """
    Vérification stricte du token JWT avec validation complète
    """
    authorization = request.headers.get("Authorization")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Token JWT manquant - Authentification requise"
        )
    
    token = authorization.split(" ")[1]
    
    try:
        # Décoder et valider le token
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        
        # Vérifications obligatoires
        required_fields = ["user_id", "username", "roles"]
        for field in required_fields:
            if field not in payload:
                raise HTTPException(
                    status_code=401,
                    detail=f"Token invalide - champ {field} manquant"
                )
        
        # Vérifier l'expiration
        exp = payload.get("exp")
        if exp and datetime.now(timezone.utc).timestamp() > exp:
            raise HTTPException(
                status_code=401,
                detail="Token expiré - Reconnexion requise"
            )
        
        return payload
        
    except jwt.InvalidTokenError as e:
        logger.warning(f"Token JWT invalide: {e}")
        raise HTTPException(
            status_code=401,
            detail="Token JWT invalide"
        )
    except Exception as e:
        logger.error(f"Erreur validation token: {e}")
        raise HTTPException(
            status_code=401,
            detail="Erreur validation authentification"
        )

async def get_current_user(request: Request) -> Dict[str, Any]:
    """
    Récupère l'utilisateur actuel depuis le token validé
    """
    return await verify_token_strict(request)

async def validate_tenant_access(request: Request, user_data: Dict[str, Any]) -> str:
    """
    Validation stricte de l'accès tenant avec isolation complète
    """
    # Extraire tenant_id depuis le token validé (source sécurisée)
    tenant_id = str(user_data.get("ecole_id") or user_data.get("tenant_id"))
    
    if not tenant_id:
        raise HTTPException(
            status_code=403,
            detail="Accès tenant non autorisé - tenant_id manquant"
        )
    
    # Validation supplémentaire du tenant
    if tenant_id not in settings.TENANTS_WHITELIST and settings.TENANTS_WHITELIST != ["*"]:
        raise HTTPException(
            status_code=403,
            detail="Accès tenant non autorisé - tenant non reconnu"
        )
    
    # Injecter dans la requête pour usage ultérieur
    request.state.tenant_id = tenant_id
    request.state.current_user = user_data
    request.state.user_id = user_data.get("user_id")
    request.state.user_roles = user_data.get("roles", [])
    
    return tenant_id

def require_roles(required_roles: List[str]):
    """
    Décorateur pour exiger des rôles spécifiques
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = kwargs.get('request') or args[0] if args else None
            if not request or not hasattr(request.state, 'user_roles'):
                raise HTTPException(
                    status_code=401,
                    detail="Authentification requise"
                )
            
            user_roles = request.state.user_roles
            if not any(role in user_roles for role in required_roles):
                raise HTTPException(
                    status_code=403,
                    detail=f"Rôles requis: {', '.join(required_roles)}"
                )
            
            return await func(*args, **kwargs)
        return wrapper
    return decorator

def require_tenant_isolation(func):
    """
    Décorateur pour garantir l'isolation tenant
    """
    @wraps(func)
    async def wrapper(*args, **kwargs):
        request = kwargs.get('request') or args[0] if args else None
        if not request or not hasattr(request.state, 'tenant_id'):
            raise HTTPException(
                status_code=403,
                detail="Isolation tenant requise"
            )
        return await func(*args, **kwargs)
    return wrapper

# Dépendances FastAPI
async def get_current_user_dependency(request: Request) -> Dict[str, Any]:
    """Dépendance FastAPI pour récupérer l'utilisateur actuel"""
    return await get_current_user(request)

async def validate_tenant_dependency(request: Request) -> str:
    """Dépendance FastAPI pour valider l'accès tenant"""
    user_data = await get_current_user(request)
    return await validate_tenant_access(request, user_data)

# Rôles système éducatif
ROLES_SYSTEM = {
    "eleve": "Élève",
    "parent": "Parent",
    "enseignant": "Enseignant",
    "titulaire": "Titulaire de classe",
    "directeur_discipline": "Directeur de discipline",
    "directeur_etudes": "Directeur des études",
    "prefet": "Préfet des études",
    "secretaire": "Secrétaire",
    "admin": "Administrateur",
    "super_admin": "Super Administrateur"
}

# Hiérarchie des permissions
ROLE_HIERARCHY = {
    "eleve": 1,
    "parent": 1,
    "enseignant": 2,
    "titulaire": 3,
    "directeur_discipline": 4,
    "directeur_etudes": 4,
    "prefet": 5,
    "secretaire": 6,
    "admin": 7,
    "super_admin": 8
}

def has_minimum_role_level(user_roles: List[str], minimum_level: int) -> bool:
    """
    Vérifie si l'utilisateur a au moins le niveau de rôle requis
    """
    user_max_level = max([ROLE_HIERARCHY.get(role, 0) for role in user_roles], default=0)
    return user_max_level >= minimum_level
