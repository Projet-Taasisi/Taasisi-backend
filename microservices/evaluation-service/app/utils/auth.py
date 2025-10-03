"""
Utilitaires pour l'authentification et l'autorisation
"""
import os
import jwt
import requests
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration de l'authentification
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8001")
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "secret_key_for_jwt")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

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
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.PyJWTError:
        # Si la vérification locale échoue, essayer avec le service d'authentification
        try:
            response = requests.post(
                f"{AUTH_SERVICE_URL}/api/auth/verify",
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

async def has_role(token: Dict = Depends(verify_token), required_roles: List[str] = None) -> Dict:
    """
    Vérifie que l'utilisateur a au moins un des rôles requis
    """
    if required_roles is None:
        return token
    
    user_roles = token.get("roles", [])
    
    # Vérifier si l'utilisateur a au moins un des rôles requis
    if not any(role in user_roles for role in required_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permissions insuffisantes pour accéder à cette ressource",
        )
    
    return token

# Rôles pour le système d'évaluation
ROLE_ENSEIGNANT = "enseignant"
ROLE_TITULAIRE = "titulaire"
ROLE_DIRECTEUR_ETUDES = "directeur_etudes"
ROLE_PREFET = "prefet"
ROLE_ADMIN = "admin"
ROLE_SUPER_ADMIN = "super_admin"

# Dépendances pour les différents rôles
async def enseignant_or_higher(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle d'enseignant
    """
    return await has_role(
        token, 
        [ROLE_ENSEIGNANT, ROLE_TITULAIRE, ROLE_DIRECTEUR_ETUDES, ROLE_PREFET, ROLE_ADMIN, ROLE_SUPER_ADMIN]
    )

async def titulaire_or_higher(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle de titulaire
    """
    return await has_role(
        token, 
        [ROLE_TITULAIRE, ROLE_DIRECTEUR_ETUDES, ROLE_PREFET, ROLE_ADMIN, ROLE_SUPER_ADMIN]
    )

async def directeur_etudes_or_higher(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle de directeur des études
    """
    return await has_role(
        token, 
        [ROLE_DIRECTEUR_ETUDES, ROLE_PREFET, ROLE_ADMIN, ROLE_SUPER_ADMIN]
    )

async def admin_only(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a au moins le rôle d'administrateur
    """
    return await has_role(token, [ROLE_ADMIN, ROLE_SUPER_ADMIN])

async def super_admin_only(token: Dict = Depends(verify_token)) -> Dict:
    """
    Vérifie que l'utilisateur a le rôle de super administrateur
    """
    return await has_role(token, [ROLE_SUPER_ADMIN])
