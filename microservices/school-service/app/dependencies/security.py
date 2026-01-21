from fastapi import Depends, HTTPException, status, Path
from typing import List, Dict
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.grades import Note
from app.models.eleve import Eleve
from app.schemas.grades import NoteCreate
from ..core.security import verify_token


async def get_current_user_with_school_check(
    ecole_id: int = Path(
        ..., description="L'ID de l'école à laquelle la ressource appartient"
    ),
    payload: dict = Depends(verify_token),
):
    """
    Dépendance de sécurité pour les routes liées à une école spécifique.

    Cette fonction vérifie que l'utilisateur authentifié a le droit d'accéder
    aux ressources de l'école spécifiée dans le chemin de l'URL.

    La logique est la suivante :
    1. Un 'super_admin' a accès à toutes les écoles.
    2. Un utilisateur normal (directeur, enseignant, etc.) n'a accès qu'à
       sa propre école.

    Lève une HTTPException 403 si l'accès n'est pas autorisé.

    Retourne:
        dict: Le payload du token décodé si l'autorisation est accordée.
    """
    user_ecole_id = payload.get("ecole_id")
    user_roles = payload.get("roles", [])

    # Le super_admin a un accès universel
    if "super_admin" in user_roles or "super_administrateur" in user_roles:
        return payload

    # Vérifier si l'utilisateur appartient à l'école demandée
    if not user_ecole_id or user_ecole_id != ecole_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès non autorisé aux ressources de cette école.",
        )

    return payload


def require_global_role(required_roles: List[str]):
    """
    Factory de dépendance pour exiger des rôles globaux (ex: super_admin).
    Cette fonction ne vérifie PAS l'appartenance à une école.
    """

    async def role_checker(payload: dict = Depends(verify_token)):
        user_roles = payload.get("roles", [])
        if not any(role in user_roles for role in required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Accès refusé. Rôles globaux requis: {', '.join(required_roles)}"
                ),
            )
        return payload

    return role_checker


def require_role_in_school(required_roles: List[str]):
    """
    Factory de dépendance qui combine la vérification de l'école et du rôle.
    Un utilisateur doit appartenir à l'école spécifiée dans le chemin
    ET avoir l'un des rôles requis.
    Le 'super_admin' a toujours accès.
    """

    async def school_and_role_checker(
        payload: dict = Depends(get_current_user_with_school_check),
    ):
        user_roles = set(payload.get("roles", []))

        # Le super_admin a déjà été validé par get_current_user_with_school_check
        # et a un accès universel, donc on le laisse passer.
        if "super_admin" in user_roles or "super_administrateur" in user_roles:
            return payload

        # Vérifier si l'utilisateur a au moins un des rôles requis
        if not any(role in user_roles for role in required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Permissions insuffisantes. Rôles requis dans cette école: "
                    f"{', '.join(required_roles)}"
                ),
            )
        return payload

    return school_and_role_checker


# --- Dépendances prêtes à l'emploi ---

# --- Dépendances pour les rôles GLOBAUX (indépendants de l'école) ---
GLOBAL_SUPER_ADMIN_ACCESS = require_global_role(["super_admin", "super_administrateur"])

# Accès nécessitant un rôle spécifique DANS L'ÉCOLE du path
ADMIN_ECOLE_ACCESS = require_role_in_school(["admin"])
DIRECTEUR_ETUDES_ECOLE_ACCESS = require_role_in_school(["admin", "directeur_etudes"])
PREFET_ECOLE_ACCESS = require_role_in_school(["admin", "directeur_etudes", "prefet"])
SECRETAIRE_ECOLE_ACCESS = require_role_in_school(
    ["admin", "directeur_etudes", "secretaire"]
)

ENSEIGNANT_ECOLE_ACCESS = require_role_in_school(
    ["admin", "directeur_etudes", "enseignant"]
)

DIRECTEUR_DISCIPLINE_ECOLE_ACCESS = require_role_in_school(
    ["admin", "directeur_etudes", "directeur_discipline"]
)


def require_permission_for_note(action: str):
    """
    Factory de dépendance pour la gestion des permissions sur les notes.
    Vérifie que l'utilisateur a le droit d'effectuer une action (create, read,
    update, delete) sur une note.

    La logique est la suivante :
    1. Un 'super_admin' a tous les droits.
    2. Un 'admin' ou 'directeur_etudes' de l'école concernée a tous les droits.
    3. Un 'enseignant' ne peut gérer que les notes qu'il a créées.
    """

    async def note_creation_checker(
        note_data: NoteCreate,
        payload: dict = Depends(verify_token),
        db: Session = Depends(get_db),
    ) -> Dict:
        eleve = db.query(Eleve).filter(Eleve.id == note_data.eleve_id).first()
        if not eleve:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Élève non trouvé"
            )

        user_ecole_id = payload.get("ecole_id")
        user_roles = set(payload.get("roles", []))
        user_link_id = payload.get("link_id")

        if "super_admin" in user_roles or "super_administrateur" in user_roles:
            return payload

        if not user_ecole_id or user_ecole_id != eleve.ecole_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès non autorisé aux ressources de cette école.",
            )

        if "admin" in user_roles or "directeur_etudes" in user_roles:
            return payload

        if "enseignant" in user_roles:
            if note_data.enseignant_link_id == user_link_id:
                return payload
            else:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Un enseignant ne peut créer des notes qu'en son propre nom.",
                )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permissions insuffisantes."
        )

    async def note_access_checker(
        note_id: int = Path(..., description="L'ID de la note"),
        payload: dict = Depends(verify_token),
        db: Session = Depends(get_db),
    ) -> Dict:
        note = db.query(Note).filter(Note.id == note_id).first()
        if not note:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Note non trouvée"
            )

        user_ecole_id = payload.get("ecole_id")
        user_roles = set(payload.get("roles", []))
        user_link_id = payload.get("link_id")

        if "super_admin" in user_roles or "super_administrateur" in user_roles:
            return {"payload": payload, "note": note}

        if not user_ecole_id or user_ecole_id != note.eleve.ecole_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès non autorisé aux ressources de cette école.",
            )

        if "admin" in user_roles or "directeur_etudes" in user_roles:
            return {"payload": payload, "note": note}

        if "enseignant" in user_roles:
            if note.enseignant_link_id == user_link_id:
                return {"payload": payload, "note": note}
            else:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Un enseignant ne peut accéder qu'à ses propres notes.",
                )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permissions insuffisantes."
        )

    if action == "create":
        return note_creation_checker
    else:  # read, update, delete
        return note_access_checker


# --- Dépendances prêtes à l'emploi pour les NOTES ---
NOTE_CREATE_ACCESS = require_permission_for_note("create")
NOTE_READ_ACCESS = require_permission_for_note("read")
NOTE_UPDATE_ACCESS = require_permission_for_note("update")
NOTE_DELETE_ACCESS = require_permission_for_note("delete")
