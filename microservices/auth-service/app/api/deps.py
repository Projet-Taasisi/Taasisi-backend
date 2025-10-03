"""Dépendances réutilisables pour les points de terminaison de l'API."""

from typing import Callable

from fastapi import Depends, HTTPException, status

from app.api.auth import get_current_active_user
from app.models.user import RoleEnum, Utilisateur


def require_role(required_role: RoleEnum) -> Callable:
    """
    Crée une dépendance qui vérifie un rôle utilisateur spécifique.

    Cette dépendance garantit que l'utilisateur actuel possède le rôle requis
    pour accéder à un point de terminaison. Elle permet également un contournement
    pour les utilisateurs SUPER_ADMIN, qui ont accès à tous les points de
    terminaison protégés par des rôles.

    Args:
        required_role: Le rôle requis pour accéder au point de terminaison.

    Returns:
        Une fonction de dépendance (`role_checker`) qui peut être utilisée
        dans les décorateurs de point de terminaison.
    """

    async def role_checker(
        current_user: Utilisateur = Depends(get_current_active_user),
    ) -> Utilisateur:
        """Vérifie le rôle de l'utilisateur, en autorisant le SUPER_ADMIN à contourner."""
        # On suppose que current_user.roles est une liste d'objets Role
        # et que chaque objet Role a un attribut 'nom'.
        user_roles = {role.nom for role in current_user.roles}

        # Le SUPER_ADMIN a un accès illimité.
        if RoleEnum.SUPER_ADMIN.value in user_roles:
            return current_user

        # Vérifie si l'utilisateur a le rôle requis.
        if required_role.value not in user_roles:
            detail = (
                f"Opération non autorisée. Requiert le rôle '{required_role.value}'."
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
        return current_user

    return role_checker
