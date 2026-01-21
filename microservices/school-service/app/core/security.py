"""
Module de sécurité renforcé pour le service school
Authentification JWT stricte, validation multi-tenant et contrôle d'accès
"""

import jwt
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from fastapi import HTTPException, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Configuration sécurisée
JWT_SECRET = os.getenv("JWT_SECRET_KEY", "change_this_secret_key_in_production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
TENANT_WHITELIST = os.getenv("TENANT_WHITELIST", "public,1,2,3").split(",")

security = HTTPBearer()


class SecurityError(Exception):
    """Exception personnalisée pour les erreurs de sécurité"""
    pass


def validate_jwt_token(token: str) -> Dict[str, Any]:
    """
    Valide un token JWT de manière stricte
    
    Args:
        token: Token JWT à valider
        
    Returns:
        Dict contenant les claims du token
        
    Raises:
        SecurityError: Si le token est invalide
    """
    try:
        # Décoder et valider le token
        payload = jwt.decode(
            token, 
            JWT_SECRET, 
            algorithms=[JWT_ALGORITHM],
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
                "require": ["exp", "iat", "user_id", "username"]
            }
        )
        
        # Vérifications supplémentaires
        current_time = datetime.now(timezone.utc).timestamp()
        
        if payload.get("exp", 0) < current_time:
            raise SecurityError("Token expiré")
            
        if not payload.get("user_id"):
            raise SecurityError("user_id manquant dans le token")
            
        if not payload.get("username"):
            raise SecurityError("username manquant dans le token")
            
        # Vérifier la présence des rôles
        if not payload.get("roles"):
            raise SecurityError("roles manquants dans le token")
            
        return payload
        
    except jwt.ExpiredSignatureError:
        raise SecurityError("Token expiré")
    except jwt.InvalidTokenError as e:
        raise SecurityError(f"Token invalide: {str(e)}")
    except Exception as e:
        raise SecurityError(f"Erreur validation token: {str(e)}")


def validate_tenant_access(token_data: Dict[str, Any]) -> str:
    """
    Valide l'accès tenant depuis le token JWT
    
    Args:
        token_data: Données décodées du token
        
    Returns:
        tenant_id validé
        
    Raises:
        SecurityError: Si l'accès tenant est invalide
    """
    # Extraire tenant_id depuis ecole_id ou tenant_id
    tenant_id = token_data.get("tenant_id") or token_data.get("ecole_id")
    
    if not tenant_id:
        raise SecurityError("tenant_id ou ecole_id manquant dans le token")
    
    tenant_id = str(tenant_id)
    
    # Vérifier contre la whitelist
    if tenant_id not in TENANT_WHITELIST:
        raise SecurityError(f"Accès refusé pour le tenant: {tenant_id}")
        
    return tenant_id


def check_role_permissions(token_data: Dict[str, Any], required_roles: List[str]) -> bool:
    """
    Vérifie les permissions basées sur les rôles
    
    Args:
        token_data: Données du token
        required_roles: Rôles requis pour l'accès
        
    Returns:
        True si l'utilisateur a les permissions
        
    Raises:
        SecurityError: Si les permissions sont insuffisantes
    """
    user_roles = token_data.get("roles", [])
    
    if not isinstance(user_roles, list):
        raise SecurityError("Format des rôles invalide")
    
    # Vérifier si l'utilisateur a au moins un des rôles requis
    if not any(role in user_roles for role in required_roles):
        raise SecurityError(
            f"Permissions insuffisantes. Rôles requis: {required_roles}, "
            f"rôles utilisateur: {user_roles}"
        )
    
    return True


async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
    """
    Dépendance FastAPI pour vérifier les tokens JWT
    
    Args:
        credentials: Credentials HTTP Bearer
        
    Returns:
        Données du token validé
        
    Raises:
        HTTPException: Si la validation échoue
    """
    try:
        token_data = validate_jwt_token(credentials.credentials)
        tenant_id = validate_tenant_access(token_data)
        
        # Ajouter tenant_id validé aux données
        token_data["validated_tenant_id"] = tenant_id
        
        return token_data
        
    except SecurityError as e:
        logger.warning(f"Échec validation token: {str(e)}")
        raise HTTPException(
            status_code=401,
            detail=f"Authentification échouée: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"}
        )
    except Exception as e:
        logger.error(f"Erreur inattendue validation token: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Erreur interne de validation"
        )


def require_roles(required_roles: List[str]):
    """
    Décorateur pour exiger des rôles spécifiques
    
    Args:
        required_roles: Liste des rôles requis
        
    Returns:
        Décorateur de fonction
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Récupérer token_data depuis les kwargs
            token_data = kwargs.get("current_user")
            if not token_data:
                raise HTTPException(
                    status_code=401,
                    detail="Token d'authentification requis"
                )
            
            try:
                check_role_permissions(token_data, required_roles)
                return await func(*args, **kwargs)
            except SecurityError as e:
                raise HTTPException(
                    status_code=403,
                    detail=str(e)
                )
        return wrapper
    return decorator


def require_admin():
    """Décorateur pour exiger les droits admin"""
    return require_roles(["admin", "super_admin"])


def require_school_access():
    """Décorateur pour exiger l'accès école"""
    return require_roles([
        "admin", "super_admin", "directeur_etudes", 
        "directeur_discipline", "enseignant", "secretaire"
    ])


async def get_current_user(token_data: Dict[str, Any] = Depends(verify_token)) -> Dict[str, Any]:
    """
    Dépendance pour récupérer l'utilisateur actuel
    
    Args:
        token_data: Données du token validé
        
    Returns:
        Informations de l'utilisateur actuel
    """
    return {
        "user_id": token_data["user_id"],
        "username": token_data["username"],
        "roles": token_data["roles"],
        "tenant_id": token_data["validated_tenant_id"]
    }


async def get_current_tenant_id(token_data: Dict[str, Any] = Depends(verify_token)) -> str:
    """
    Dépendance pour récupérer le tenant_id actuel
    
    Args:
        token_data: Données du token validé
        
    Returns:
        tenant_id validé
    """
    return token_data["validated_tenant_id"]
