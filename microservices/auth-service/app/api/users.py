"""Endpoints API pour la gestion des utilisateurs."""

import logging
from datetime import datetime, timezone
from typing import Annotated, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    Response,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core.messaging import publish_event
from ..core.metrics import measure_execution_time
from ..db.session import get_db_session as get_db
from ..models.user import (
    Role,
    RoleEnum,
    Utilisateur,
    UtilisateurEcole,
)
from ..schemas.user import (
    AssignationRoleEcole,  # Ajout de l'importation
    MiseAJourRoleUtilisateur,
    SchemaUtilisateur,
    UtilisateurMiseAJour,
)
from ..core.security import decode_token, get_password_hash, oauth2_scheme

# Configuration du logging
logger = logging.getLogger(__name__)

router = APIRouter()


# Fonction pour obtenir l'utilisateur actuel
@measure_execution_time(operation_name="get_current_user")
async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Utilisateur:
    """Récupère l'utilisateur actuel à partir du token JWT.

    Args:
        token: Token JWT d'authentification.
        db: Session de base de données.

    Returns:
        Utilisateur: L'utilisateur correspondant au token.

    Raises:
        HTTPException: Si le token est invalide ou l'utilisateur introuvable.

    """
    payload = decode_token(token)
    username = payload.get("sub")

    if username is None:
        logger.warning(
            "Token d'authentification invalide - 'sub' manquant",
            extra={"payload_keys": list(payload.keys()) if payload else []},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token d'authentification invalide",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Utilisation d'une requête asynchrone
    result = await db.execute(
        select(Utilisateur)
        .options(selectinload(Utilisateur.roles), selectinload(Utilisateur.ecoles))
        .filter(Utilisateur.nom_utilisateur == username)
    )
    user = result.scalar_one_or_none()

    if user is None:
        logger.warning(
            "Utilisateur non trouvé pour le nom d'utilisateur: %s",
            username,
            extra={"username": username},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utilisateur non trouvé",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


# Fonction pour vérifier les permissions administratives
@measure_execution_time(operation_name="check_admin_access")
async def check_admin_access(
    current_user: Annotated[Utilisateur, Depends(get_current_user)],
) -> Utilisateur:
    """Vérifie si l'utilisateur a des droits administratifs (Super Administrateur ou Administrateur).

    Args:
        current_user: L'utilisateur actuel.

    Returns:
        Utilisateur: L'utilisateur actuel s'il a les droits requis.

    Raises:
        HTTPException: Si l'utilisateur n'a pas les droits admin.

    """
    admin_roles = {RoleEnum.SUPER_ADMINISTRATEUR.value, RoleEnum.ADMINISTRATEUR.value}
    user_roles = {role.nom.value for role in current_user.roles}

    if not admin_roles.intersection(user_roles):
        logger.warning(
            "Accès refusé pour l'utilisateur %s. Droits administratifs requis.",
            current_user.nom_utilisateur,
            extra={
                "user_id": current_user.id,
                "username": current_user.nom_utilisateur,
                "user_roles": list(user_roles),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès refusé. Droits administratifs requis.",
        )

    return current_user


# Obtenir tous les utilisateurs (administrateurs uniquement)
@router.get("/", response_model=List[SchemaUtilisateur])
@measure_execution_time(operation_name="get_users_endpoint", log_level="INFO")
async def get_users(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(check_admin_access)],
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    role: Optional[str] = None,
    ecole_id: Optional[int] = Query(None, description="Filtre par école"),
) -> List[Utilisateur]:
    """Récupérer la liste des utilisateurs.

    Supporte le filtrage par recherche textuelle, rôle et école.
    Les administrateurs ne peuvent voir que les utilisateurs de leurs écoles,
    tandis que les super administrateurs peuvent voir tous les utilisateurs.
    """
    try:
        query = select(Utilisateur).filter(not Utilisateur.est_supprime)

        # Filtrage par recherche textuelle sur le nom complet
        if search:
            search_term = f"%{search}%"
            query = query.filter(Utilisateur.nom_complet.ilike(search_term))

        # Filtre par rôle
        if role:
            try:
                role_enum = RoleEnum(role.lower())
                query = query.join(Utilisateur.roles).filter(Role.nom == role_enum)
            except ValueError:
                logger.warning(f"Rôle de filtrage invalide: {role}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Le rôle '{role}' n'est pas valide.",
                )

        # Filtre par école
        if ecole_id:
            query = query.join(Utilisateur.ecoles).filter(
                UtilisateurEcole.ecole_id == ecole_id
            )

        # Super Admin voit tout, Admin ne voit que les utilisateurs de ses écoles
        current_user_roles = {r.nom.value for r in current_user.roles}
        if RoleEnum.SUPER_ADMINISTRATEUR.value not in current_user_roles:
            admin_ecoles_ids = {ue.ecole_id for ue in current_user.ecoles}
            if not admin_ecoles_ids:
                return []  # Un admin sans école ne voit personne

            # Appliquer le filtre des écoles de l'admin
            query = query.join(Utilisateur.ecoles).filter(
                UtilisateurEcole.ecole_id.in_(list(admin_ecoles_ids))
            )

        # Éviter les doublons si un utilisateur est dans plusieurs écoles visibles
        query = query.distinct()

        # Appliquer la pagination
        query = query.offset(skip).limit(limit)

        # Exécuter la requête
        result = await db.execute(query)
        utilisateurs = result.scalars().all()

        logger.info(
            (
                "Recherche d'utilisateurs par %s avec les filtres: "
                "search='%s', role='%s', ecole_id='%s'. %d utilisateurs trouvés."
            ),
            current_user.nom_utilisateur,
            search,
            role,
            ecole_id,
            len(utilisateurs),
            extra={
                "user_id": current_user.id,
                "filters": {"search": search, "role": role, "ecole_id": ecole_id},
                "results_count": len(utilisateurs),
            },
        )
        return utilisateurs

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(
            "Erreur interne lors de la récupération des utilisateurs.",
            extra={"user_id": current_user.id, "error": str(e)},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur interne du serveur.",
        )


@router.get("/{user_id}", response_model=SchemaUtilisateur)
@measure_execution_time(operation_name="get_user_endpoint", log_level="INFO")
async def get_user(
    user_id: Annotated[int, Path(..., gt=0)],
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(get_current_user)],
) -> Utilisateur:
    """Récupère un utilisateur par son ID avec vérification des permissions."""
    user_to_get = await db.get(
        Utilisateur,
        user_id,
        options=[selectinload(Utilisateur.roles), selectinload(Utilisateur.ecoles)],
    )

    if not user_to_get or user_to_get.est_supprime:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")

    # Vérification des permissions
    await _check_update_permissions(current_user, user_to_get, db)
    return user_to_get


async def _check_update_permissions(
    current_user: Utilisateur,
    user: Utilisateur,
    db: AsyncSession,
) -> None:
    """Vérifie si l'utilisateur actuel a la permission de modifier l'utilisateur cible."""
    if current_user.id == user.id:
        return

    current_user_roles = set()
    for role in current_user.roles:
        current_user_roles.add(role.nom.value)
    if RoleEnum.SUPER_ADMINISTRATEUR in current_user_roles:
        return

    if RoleEnum.ADMINISTRATEUR in current_user_roles:
        admin_school_ids = {ue.ecole_id for ue in current_user.ecoles}
        user_school_ids = set()
        for ue in user.ecoles:
            user_school_ids.add(ue.ecole_id)
        if admin_school_ids.intersection(user_school_ids):
            return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Accès refusé pour cette action.",
    )


@router.put("/{user_id}", response_model=SchemaUtilisateur)
@measure_execution_time(operation_name="update_user_endpoint", log_level="INFO")
async def update_user(
    user_data: UtilisateurMiseAJour,
    user_id: Annotated[int, Path(..., gt=0)],
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(get_current_user)],
) -> Utilisateur:
    """Met à jour les informations d'un utilisateur."""
    async with db.begin():
        user = await db.get(Utilisateur, user_id)
        if not user or user.est_supprime:
            raise HTTPException(status_code=404, detail="Utilisateur non trouvé")

        await _check_update_permissions(current_user, user, db)

        update_data = user_data.model_dump(exclude_unset=True)
        if not update_data:
            return user

        updated_fields = []
        for field, value in update_data.items():
            if value is None or getattr(user, field, None) == value:
                continue

            if field == "mot_de_passe":
                user.mot_de_passe_hash = get_password_hash(value)
            elif field == "email":
                res = await db.execute(select(Utilisateur).filter_by(email=value))
                if res.scalars().first():
                    raise HTTPException(
                        status_code=409, detail="Cet email est déjà utilisé."
                    )
                user.email = value
            else:
                setattr(user, field, value)
            updated_fields.append(field)

        if updated_fields:
            user.date_mise_a_jour = datetime.now(timezone.utc)
            await db.flush()
            await publish_event(
                "user.updated",
                {"user_id": user_id, "updated_fields": updated_fields},
            )

    await db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
@measure_execution_time(operation_name="delete_user_endpoint", log_level="INFO")
async def delete_user(
    user_id: Annotated[int, Path(..., gt=0)],
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(get_current_user)],
) -> Response:
    """Supprime (soft delete) un utilisateur."""
    async with db.begin():
        user_to_delete = await db.get(Utilisateur, user_id)
        if not user_to_delete:
            raise HTTPException(status_code=404, detail="Utilisateur non trouvé")

        await _check_update_permissions(current_user, user_to_delete, db)

        if user_to_delete.id == current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Un utilisateur ne peut pas se supprimer lui-même.",
            )

        user_to_delete.est_supprime = True
        user_to_delete.date_suppression = datetime.now(timezone.utc)
        await publish_event("user.deleted", {"user_id": user_id})

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{user_id}/roles", response_model=SchemaUtilisateur)
@measure_execution_time(operation_name="update_user_roles_endpoint", log_level="INFO")
async def update_user_roles(
    role_data: MiseAJourRoleUtilisateur,
    user_id: Annotated[int, Path(..., gt=0)],
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(check_admin_access)],
) -> Utilisateur:
    """Met à jour les rôles d'un utilisateur (Super Administrateur uniquement)."""
    # 1. Vérification des permissions (Super Administrateur uniquement)
    current_user_roles = {r.nom for r in current_user.roles}
    if RoleEnum.SUPER_ADMINISTRATEUR not in current_user_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Action réservée aux Super Administrateurs.",
        )

    # 2. Validation des rôles d'entrée
    try:
        requested_roles_enum = {RoleEnum(r) for r in role_data.roles}
    except ValueError as e:
        logger.warning(
            "Tentative de mise à jour de rôle avec un nom de rôle invalide: %s",
            e,
            extra={
                "target_user_id": user_id,
                "requested_roles": role_data.roles,
                "admin_user_id": current_user.id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Le nom de rôle fourni est invalide: {e}",
        )

    async with db.begin():
        # 3. Récupération de l'utilisateur à mettre à jour
        user = await db.get(
            Utilisateur, user_id, options=[selectinload(Utilisateur.roles)]
        )
        if not user or user.est_supprime:
            raise HTTPException(status_code=404, detail="Utilisateur non trouvé")

        # 4. Règle de sécurité : un super-admin ne peut pas se retirer ce rôle lui-même
        if (
            user.id == current_user.id
            and RoleEnum.SUPER_ADMINISTRATEUR not in requested_roles_enum
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Un super-administrateur ne peut pas retirer son propre rôle de super-administrateur.",
            )

        # 5. Récupération des objets Role depuis la base de données
        result = await db.execute(
            select(Role).filter(Role.nom.in_(requested_roles_enum))
        )
        roles_to_set = result.scalars().all()

        if len(roles_to_set) != len(requested_roles_enum):
            logger.error(
                "Incohérence DB: certains rôles valides n'ont pas été trouvés.",
                extra={
                    "requested": list(requested_roles_enum),
                    "found_count": len(roles_to_set),
                },
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Incohérence dans la base de données des rôles.",
            )

        # 6. Mise à jour des rôles et publication d'événement
        user.roles = roles_to_set
        user.date_mise_a_jour = datetime.now(timezone.utc)

        await publish_event(
            "user.roles.updated",
            {
                "user_id": str(user.id),
                "updated_by": str(current_user.id),
                "new_roles": [r.value for r in requested_roles_enum],
            },
        )

        logger.info(
            "Les rôles de l'utilisateur %s (ID: %s) ont été mis à jour par %s (ID: %s).",
            user.nom_utilisateur,
            user.id,
            current_user.nom_utilisateur,
            current_user.id,
            extra={
                "target_user_id": user.id,
                "admin_user_id": current_user.id,
                "new_roles": [r.value for r in requested_roles_enum],
            },
        )

    # 7. Rafraîchissement de l'objet pour retourner les données à jour
    await db.refresh(user, attribute_names=["roles"])
    return user


@router.post(
    "/users/{user_id}/schools",
    status_code=status.HTTP_201_CREATED,
    response_model=SchemaUtilisateur,
)
@measure_execution_time(operation_name="assign_user_to_school_endpoint")
async def assign_user_to_school(
    user_id: int,
    assignment_data: AssignationRoleEcole,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(check_admin_access)],
) -> Utilisateur:
    """Assigne un utilisateur à une école avec un rôle spécifique."""
    async with db.begin():
        # 1. Récupérer l'utilisateur et l'école cibles
        user_to_assign = await db.get(Utilisateur, user_id)
        if not user_to_assign or user_to_assign.est_supprime:
            raise HTTPException(status_code=404, detail="Utilisateur non trouvé")

        # 2. Vérifier les permissions de l'administrateur
        current_user_roles = {r.nom for r in current_user.roles}
        if RoleEnum.SUPER_ADMINISTRATEUR not in current_user_roles:
            admin_school_ids = {ue.ecole_id for ue in current_user.ecoles}
            if assignment_data.ecole_id not in admin_school_ids:
                raise HTTPException(
                    status_code=403,
                    detail="Accès refusé. Vous ne pouvez assigner des utilisateurs qu'à vos propres écoles.",
                )

        # 3. Vérifier si l'assignation existe déjà
        existing_assignment_stmt = select(UtilisateurEcole).filter_by(
            utilisateur_id=user_id, ecole_id=assignment_data.ecole_id
        )
        result = await db.execute(existing_assignment_stmt)
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=409, detail="L'utilisateur est déjà assigné à cette école."
            )

        # 4. Créer la nouvelle assignation
        new_assignment = UtilisateurEcole(
            utilisateur_id=user_id,
            ecole_id=assignment_data.ecole_id,
            role_nom=assignment_data.role,
        )
        db.add(new_assignment)

        # 5. Publier l'événement et journaliser
        await publish_event(
            "user.school.assigned",
            {
                "user_id": str(user_id),
                "school_id": str(assignment_data.ecole_id),
                "role": assignment_data.role.value,
                "assigned_by": str(current_user.id),
            },
        )
        logger.info(
            "Utilisateur %s (ID: %s) assigné à l'école ID %s avec le rôle %s par %s.",
            user_to_assign.nom_utilisateur,
            user_id,
            assignment_data.ecole_id,
            assignment_data.role.value,
            current_user.nom_utilisateur,
        )

    await db.refresh(user_to_assign, attribute_names=["ecoles"])
    return user_to_assign


# Retirer un utilisateur d'une école
@router.delete(
    "/users/{user_id}/schools/{school_id}", status_code=status.HTTP_204_NO_CONTENT
)
@measure_execution_time(operation_name="remove_user_from_school_endpoint")
async def remove_user_from_school(
    user_id: int,
    school_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[Utilisateur, Depends(check_admin_access)],
) -> Response:
    """Retire un utilisateur d'une école."""
    async with db.begin():
        # 1. Vérifier les permissions de l'administrateur
        current_user_roles = {r.nom for r in current_user.roles}
        if RoleEnum.SUPER_ADMINISTRATEUR not in current_user_roles:
            admin_school_ids = {ue.ecole_id for ue in current_user.ecoles}
            if school_id not in admin_school_ids:
                raise HTTPException(
                    status_code=403,
                    detail="Accès refusé. Vous ne pouvez retirer des utilisateurs que de vos propres écoles.",
                )

        # 2. Trouver l'assignation à supprimer
        stmt = select(UtilisateurEcole).filter_by(
            utilisateur_id=user_id, ecole_id=school_id
        )
        result = await db.execute(stmt)
        assignment_to_delete = result.scalar_one_or_none()

        if not assignment_to_delete:
            raise HTTPException(
                status_code=404,
                detail="L'utilisateur n'est pas assigné à cette école.",
            )

        # 3. Supprimer l'assignation
        await db.delete(assignment_to_delete)

        # 4. Publier un événement et journaliser
        await publish_event(
            "user.school.removed",
            {
                "user_id": str(user_id),
                "school_id": str(school_id),
                "removed_by": str(current_user.id),
            },
        )
        logger.info(
            "Utilisateur ID %s retiré de l'école ID %s par %s.",
            user_id,
            school_id,
            current_user.nom_utilisateur,
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Récupérer le profil de l'utilisateur actuel
@router.get("/me")
@measure_execution_time(operation_name="get_user_me_endpoint", log_level="INFO")
async def get_user_me(
    current_user: Annotated[Utilisateur, Depends(get_current_user)],
) -> SchemaUtilisateur:
    """Récupérer le profil de l'utilisateur actuellement connecté.

    Args:
        current_user: L'utilisateur actuel authentifié via token.

    Returns:
        SchemaUtilisateur: Le profil complet de l'utilisateur actuel.

    """
    logger.info(
        "Récupération du profil /me par l'utilisateur %s (ID: %s).",
        current_user.nom_utilisateur,
        current_user.id,
        extra={"requesting_user_id": current_user.id},
    )
    return current_user
