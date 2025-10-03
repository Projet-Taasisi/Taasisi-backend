"""Module de su00e9curitu00e9 pour le service de rapports"""

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import logging

from app.core.config import settings

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# Schu00e9ma OAuth2 pour la ru00e9cupu00e9ration du token
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


class TokenData(BaseModel):
    """Donnu00e9es du token JWT"""
    sub: str  # ID utilisateur
    role: str  # Ru00f4le utilisateur
    ecole_id: Optional[int] = None  # ID de l'u00e9cole
    exp: datetime  # Date d'expiration
    permissions: List[str] = []  # Permissions spu00e9cifiques


async def get_token_data(token: str = Depends(oauth2_scheme)) -> Optional[TokenData]:
    """Ru00e9cupu00e8re et vu00e9rifie les donnu00e9es du token JWT"""
    if not token:
        return None

    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id = payload.get("sub")
        role = payload.get("role")
        ecole_id = payload.get("ecole_id")
        exp = datetime.fromtimestamp(payload.get("exp"))
        permissions = payload.get("permissions", [])

        if user_id is None or role is None:
            return None

        return TokenData(
            sub=user_id,
            role=role,
            ecole_id=ecole_id,
            exp=exp,
            permissions=permissions
        )
    except JWTError as e:
        logger.error(f"JWT error: {str(e)}")
        return None
    except Exception as e:
        logger.error(f"Token verification error: {str(e)}")
        return None


class RoleChecker:
    """Vu00e9rificateur de ru00f4les pour les autorisations"""

    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    async def __call__(self, token_data: Optional[TokenData] = Depends(get_token_data)):
        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Non authentifiu00e9",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if "*" in self.allowed_roles or token_data.role in self.allowed_roles:
            return token_data

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pas les permissions nu00e9cessaires"
        )


# Vu00e9rificateurs de ru00f4les spu00e9cifiques
allow_super_admin = RoleChecker(["ROLE_SUPER_ADMIN"])
allow_admin_ecole = RoleChecker(["ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE"])
allow_prefet = RoleChecker(["ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET"])
allow_directeur_etudes = RoleChecker([
    "ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES"
])
allow_directeur_discipline = RoleChecker([
    "ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET", "ROLE_DIRECTEUR_DISCIPLINE"
])
allow_secretaire = RoleChecker([
    "ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET", "ROLE_SECRETAIRE"
])
allow_comptable = RoleChecker([
    "ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET", "ROLE_COMPTABLE"
])
allow_titulaire = RoleChecker([
    "ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET", 
    "ROLE_DIRECTEUR_ETUDES", "ROLE_TITULAIRE"
])
allow_enseignant = RoleChecker([
    "ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE", "ROLE_PREFET", 
    "ROLE_DIRECTEUR_ETUDES", "ROLE_TITULAIRE", "ROLE_ENSEIGNANT"
])


async def verify_report_access(token_data: TokenData, report_type: str) -> bool:
    """Vu00e9rifie si l'utilisateur a accu00e8s au type de rapport spu00e9cifiu00e9"""
    if not token_data:
        return False

    # Super admin et admin d'u00e9cole ont accu00e8s u00e0 tous les rapports
    if token_data.role in ["ROLE_SUPER_ADMIN", "ROLE_ADMIN_ECOLE"]:
        return True

    # Vu00e9rifier l'accu00e8s spu00e9cifique au type de rapport selon le ru00f4le
    role_reports = settings.ADMIN_LEVELS.get(token_data.role, [])
    return "*" in role_reports or report_type in role_reports


async def check_report_access(report_type: str, token_data: TokenData = Depends(get_token_data)):
    """Vu00e9rifie l'accu00e8s u00e0 un type de rapport spu00e9cifique"""
    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Non authentifiu00e9",
            headers={"WWW-Authenticate": "Bearer"},
        )

    has_access = await verify_report_access(token_data, report_type)
    if not has_access:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Pas les permissions nu00e9cessaires pour accu00e9der aux rapports de type {report_type}"
        )

    return token_data
