"""Schéma Pydantic pour l'énumération des rôles, spécifique au contexte de l'école."""

import enum


class Role(str, enum.Enum):
    """
    Énumération des rôles des utilisateurs dans le contexte d'une école.
    Doit être un sous-ensemble synchronisé avec auth-service.Role.
    """

    ADMINISTRATEUR = "admin"
    PREFET = "prefet"
    DIRECTEUR_ETUDES = "directeur_etudes"
    DIRECTEUR_DISCIPLINE = "directeur_discipline"
    SECRETAIRE = "secretaire"
    COMPTABLE = "comptable"
    ENSEIGNANT = "enseignant"
    PARENT = "parent"


# Alias pour la compatibilité sémantique et éviter de casser les imports existants
RoleEnum = Role
