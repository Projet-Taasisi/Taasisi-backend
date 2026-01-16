"""
Fonctions de sécurité pour la gestion des mots de passe, des jetons JWT et des permissions.
"""

import logging
from typing import Optional, Tuple

from fastapi import HTTPException, status, Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import ValidationError

from .config import settings
from ..schemas.auth import ChargeUtileJeton

# Configuration
logger = logging.getLogger(__name__)
contexte_mdp = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="connexion/mot-de-passe")

# Exceptions
EXCEPTION_IDENTIFIANTS_INVALIDES = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Impossible de valider les identifiants",
    headers={"WWW-Authenticate": "Bearer"},
)


# Fonctions de mot de passe
def verifier_mot_de_passe(mot_de_passe_clair: str, mot_de_passe_hashe: str) -> bool:
    """Vérifie un mot de passe par rapport à un hash."""
    return contexte_mdp.verify(mot_de_passe_clair, mot_de_passe_hashe)


def get_password_hash(mot_de_passe: str) -> str:
    """Hashe un mot de passe pour le stockage."""
    return contexte_mdp.hash(mot_de_passe)


def verifier_et_mettre_a_jour_mot_de_passe(
    mot_de_passe_clair: str, mot_de_passe_hashe: str
) -> Tuple[bool, Optional[str]]:
    """
    Vérifie le mot de passe et retourne un nouveau hash si nécessaire.

    Returns:
        (valide, nouveau_hash):
        - valide: True si le mot de passe est correct.
        - nouveau_hash: Un nouveau hash si l'actuel est obsolète (migration), sinon None.
    """
    valide, nouveau_hash = contexte_mdp.verify_and_update(
        mot_de_passe_clair, mot_de_passe_hashe
    )
    return valide, nouveau_hash


# Fonctions de jeton
def creer_jeton(payload: dict) -> str:
    """Crée un nouveau jeton JWT à partir d'une charge utile."""
    à_encoder = payload.copy()

    # Ajouter iat et nbf si manquants ou None (requis par EnhancedSecurityMiddleware)
    from datetime import datetime, timezone

    now = int(datetime.now(timezone.utc).timestamp())
    if not à_encoder.get("iat"):
        à_encoder["iat"] = now
    if not à_encoder.get("nbf"):
        à_encoder["nbf"] = now

    return jwt.encode(
        à_encoder, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )


def decode_token(token: str) -> Optional[ChargeUtileJeton]:
    """Décode un jeton JWT et retourne la charge utile si valide."""
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        donnees_jeton = ChargeUtileJeton(**payload)
        if donnees_jeton.type != "access":
            logger.warning("Type de jeton invalide: '%s'", donnees_jeton.type)
            return None
        return donnees_jeton
    except (JWTError, ValidationError) as e:
        logger.warning(
            "Échec de validation du jeton d'accès: %s",
            e,
            extra={"prefixe_jeton": token[:8]},
        )
        return None
