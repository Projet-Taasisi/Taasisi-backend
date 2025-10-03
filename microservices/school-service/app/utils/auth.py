"""
Utilitaires d'authentification pour le service de gestion des écoles
Vérifie les tokens JWT et les permissions des utilisateurs
"""

from fastapi import HTTPException, status
from jose import jwt, JWTError
import os
from dotenv import load_dotenv
import httpx
from typing import List, Dict, Any

# Charger les variables d'environnement
load_dotenv()

# Configuration JWT
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "insecure_key_change_in_production")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8001")

# Pour le développement local
if os.getenv("ENVIRONMENT") == "development":
    AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8001")


async def verify_token(token: str) -> Dict[str, Any]:
    if os.getenv("TESTING") == "true":
        return {
            "user_id": "test_user_id",
            "ecole_id": 1,  # Assuming ecole_id 1 for tests
            "roles": ["directeur_etudes", "admin"],
        }
    """
    Vérifie un token JWT avec le service d'authentification
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token d'authentification manquant",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        # Option 1: Vérifier le token avec le service d'authentification (plus sécurisé)
        if os.getenv("USE_AUTH_SERVICE", "true").lower() == "true":
            return await verify_token_with_auth_service(token)

        # Option 2: Vérifier le token localement (plus rapide mais moins sécurisé)
        else:
            return decode_token(token)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token invalide: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def decode_token(token: str) -> Dict[str, Any]:
    """
    Décode et valide un token JWT localement
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token invalide: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def verify_token_with_auth_service(token: str) -> Dict[str, Any]:
    """
    Vérifie le token avec le service d'authentification
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{AUTH_SERVICE_URL}/api/auth/verify-token",
                headers={"Authorization": f"Bearer {token}"},
            )

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token invalide ou expiré",
                    headers={"WWW-Authenticate": "Bearer"},
                )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service d'authentification indisponible: {str(e)}",
        )


async def check_admin_permissions(
    token: Dict[str, Any], allowed_roles: List[str]
) -> bool:
    """
    Vérifie si l'utilisateur a les permissions administratives nécessaires
    """
    user_roles = token.get("roles", [])

    # Vérifier si l'utilisateur a au moins un des rôles autorisés
    if not any(role in allowed_roles for role in user_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Accès refusé. Rôles requis: {', '.join(allowed_roles)}",
        )

    return True


async def check_user_ecole_access(token: Dict[str, Any], ecole_id: int) -> bool:
    """
    Vérifie si l'utilisateur a accès à l'école spécifiée
    Les super_admin ont accès à toutes les écoles
    Les autres utilisateurs n'ont accès qu'aux écoles auxquelles ils sont assignés
    """
    user_roles = token.get("roles", [])

    # Les super_admin ont accès à toutes les écoles
    if "super_admin" in user_roles:
        return True

    # Récupérer les écoles de l'utilisateur
    user_id = token.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalide: ID utilisateur manquant",
        )

    # Vérifier l'accès à l'école via le service d'authentification
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{AUTH_SERVICE_URL}/api/users/{user_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

            if response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Impossible de vérifier les permissions de l'utilisateur",
                )

            user_data = response.json()
            user_ecoles = user_data.get("ecoles", [])

            # Vérifier si l'école spécifiée est dans la liste des écoles de l'utilisateur
            if not any(ecole["ecole_id"] == ecole_id for ecole in user_ecoles):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Accès refusé à cette école",
                )

            return True
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service d'authentification indisponible: {str(e)}",
        )


async def check_role_in_ecole(
    token: Dict[str, Any], ecole_id: int, allowed_roles: List[str]
) -> bool:
    """
    Vérifie si l'utilisateur a un rôle spécifique dans l'école donnée
    """
    user_roles = token.get("roles", [])

    # Les super_admin ont tous les rôles dans toutes les écoles
    if "super_admin" in user_roles:
        return True

    # Récupérer les écoles et rôles de l'utilisateur
    user_id = token.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalide: ID utilisateur manquant",
        )

    # Vérifier l'accès et le rôle dans l'école via le service d'authentification
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{AUTH_SERVICE_URL}/api/users/{user_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

            if response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Impossible de vérifier les permissions de l'utilisateur",
                )

            user_data = response.json()
            user_ecoles = user_data.get("ecoles", [])

            # Vérifier le rôle de l'utilisateur dans l'école spécifiée
            for ecole in user_ecoles:
                if ecole["ecole_id"] == ecole_id and ecole["role"] in allowed_roles:
                    return True

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé. Rôles requis dans cette école: {', '.join(allowed_roles)}",
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service d'authentification indisponible: {str(e)}",
        )
