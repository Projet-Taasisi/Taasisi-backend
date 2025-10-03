"""
Module d'authentification et d'autorisation pour le service d'évaluation
Préparé pour utiliser la bibliothèque partagée à l'avenir
"""
import jwt
import requests
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, List, Optional

from app.core.config import settings

# Security scheme pour Swagger UI
security = HTTPBearer()

async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict:
    """
    Vérifie la validité du token JWT
    Renvoie les informations du token décodé si valide
    """
    token = credentials.credentials
    try:
        # Essayer d'abord la vérification locale
        payload = jwt.decode(
            token, 
            settings.JWT_SECRET_KEY, 
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except jwt.PyJWTError:
        # Si la vérification locale échoue, essayer avec le service d'authentification
        try:
            response = requests.post(
                f"{settings.AUTH_SERVICE_URL}/api/auth/verify",
                json={"token": token}
            )
            if response.status_code == 200:
                return response.json()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token invalide ou expiré",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except requests.RequestException:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Service d'authentification indisponible",
                headers={"WWW-Authenticate": "Bearer"},
            )

def has_role(token: Dict = Depends(verify_token), required_roles: List[str] = None) -> Dict:
    """
    Vérifie que l'utilisateur a au moins un des rôles requis
    """
    if not required_roles:
        return token
    
    user_roles = token.get("roles", [])
    
    # Vérifier si l'utilisateur a au moins un des rôles requis
    for role in required_roles:
        if role in user_roles:
            return token
    
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Vous n'avez pas les permissions nécessaires",
    )

# Rôles pour le système d'évaluation
ROLE_ENSEIGNANT = "enseignant"
ROLE_TITULAIRE = "titulaire"
ROLE_DIRECTEUR_ETUDES = "directeur_etudes"
ROLE_ADMIN = "admin"
ROLE_SUPER_ADMIN = "super_admin"

def enseignant_or_higher(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle d'enseignant
    """
    return has_role(
        token=token,
        required_roles=[ROLE_ENSEIGNANT, ROLE_TITULAIRE, ROLE_DIRECTEUR_ETUDES, ROLE_ADMIN, ROLE_SUPER_ADMIN]
    )

def titulaire_or_higher(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle de titulaire
    """
    return has_role(
        token=token,
        required_roles=[ROLE_TITULAIRE, ROLE_DIRECTEUR_ETUDES, ROLE_ADMIN, ROLE_SUPER_ADMIN]
    )

def directeur_etudes_or_higher(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle de directeur des études
    """
    return has_role(
        token=token,
        required_roles=[ROLE_DIRECTEUR_ETUDES, ROLE_ADMIN, ROLE_SUPER_ADMIN]
    )

def admin_only(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle d'administrateur
    """
    return has_role(token=token, required_roles=[ROLE_ADMIN, ROLE_SUPER_ADMIN])

def super_admin_only(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a le rôle de super administrateur
    """
    return has_role(token=token, required_roles=[ROLE_SUPER_ADMIN])

async def get_current_user(token: Dict = Depends(verify_token)) -> Dict:
    """
    Récupère l'utilisateur courant à partir du token JWT
    """
    return token
