"""
Service pour l'interaction avec Firebase Authentication.

Ce module fournit une classe de service pour valider les jetons
d'identification Firebase et gérer les informations utilisateur associées.
"""

from fastapi import HTTPException, status
from firebase_admin.auth import (
    ExpiredIdTokenError,
    InvalidIdTokenError,
    RevokedIdTokenError,
)

from app.core.firebase import firebase_auth


class FirebaseService:
    """Encapsule la logique de communication avec Firebase Auth."""

    async def verifier_jeton_id(self, jeton: str) -> dict:
        """Valide un jeton d'identification Firebase.

        Args:
            jeton: Le jeton JWT du client après connexion Firebase.

        Returns:
            Un dictionnaire avec les informations de l'utilisateur.

        Raises:
            HTTPException: Si le jeton est invalide.
        """
        try:
            # `check_revoked=True` est crucial pour la sécurité.
            decoded_token = firebase_auth.verify_id_token(jeton, check_revoked=True)
            return decoded_token
        except ExpiredIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Le jeton Firebase a expiré.",
            )
        except InvalidIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Le jeton Firebase est invalide.",
            )
        except RevokedIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Le jeton Firebase a été révoqué.",
            )
        except Exception as e:
            # Capturer toute autre exception potentielle.
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Erreur interne de validation du jeton: {e}",
            )


# Service instancié pour l'injection de dépendances.
def get_firebase_service() -> FirebaseService:
    """Injecte le service Firebase comme dépendance."""
    return FirebaseService()
