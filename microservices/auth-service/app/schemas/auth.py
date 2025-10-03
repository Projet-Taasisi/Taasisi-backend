"""
Schémas pour l'authentification et la gestion des jetons.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, validator

from app.schemas.user import UtilisateurPublic


class Jeton(BaseModel):
    """Schéma pour la réponse JWT."""

    jeton_acces: str
    jeton_actualisation: str
    type_jeton: str = "bearer"
    expiration_jeton_acces: datetime
    utilisateur: UtilisateurPublic


class ChargeUtileJeton(BaseModel):
    """Schéma pour le contenu de la charge utile JWT."""

    sub: UUID  # Le sujet du jeton (UUID de l'utilisateur)
    tenant_id: Optional[str] = None
    exp: datetime
    jti: str  # ID du JWT, pour la révocation
    type: str  # Type de jeton (par exemple, 'access' ou 'refresh')


class RequeteConnexionFirebase(BaseModel):
    """Schéma pour une connexion via un jeton d'identification Firebase."""

    jeton_firebase: str


class RequeteConnexionMotDePasse(BaseModel):
    """Schéma pour une connexion via nom d'utilisateur/mot de passe."""

    nom_utilisateur: str
    mot_de_passe: str


class RequeteJetonActualisation(BaseModel):
    """Schéma pour une requête de rafraîchissement de jeton."""

    jeton_actualisation: str


class RequeteReinitialisationMotDePasse(BaseModel):
    """Schéma pour une requête de réinitialisation de mot de passe."""

    email: EmailStr


class ConfirmationReinitialisationMotDePasse(BaseModel):
    """Schéma pour confirmer une réinitialisation de mot de passe."""

    jeton: str
    nouveau_mot_de_passe: str
    confirmation_mot_de_passe: str

    @validator("confirmation_mot_de_passe")
    def les_mots_de_passe_correspondent(cls, v, values):
        if (
            "nouveau_mot_de_passe" in values
            and v != values["nouveau_mot_de_passe"]
        ):
            raise ValueError("Les mots de passe ne correspondent pas")
        return v


class RequeteChangementMotDePasse(BaseModel):
    """Schéma pour une requête de changement de mot de passe."""

    mot_de_passe_actuel: str
    nouveau_mot_de_passe: str
    confirmation_mot_de_passe: str

    @validator("confirmation_mot_de_passe")
    def les_mots_de_passe_correspondent(cls, v, values):
        if (
            "nouveau_mot_de_passe" in values
            and v != values["nouveau_mot_de_passe"]
        ):
            raise ValueError("Les mots de passe ne correspondent pas")
        return v
