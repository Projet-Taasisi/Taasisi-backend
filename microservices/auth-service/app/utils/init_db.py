"""
Utilitaire pour initialiser la base de données avec les rôles et utilisateurs par défaut.

Utilise des sessions SQLAlchemy asynchrones et supporte les transactions.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import text

from ..models.user import Utilisateur, Role, RoleEnum, StatutUtilisateurEnum

from ..core.metrics import measure_execution_time

import logging

logger = logging.getLogger(__name__)


@measure_execution_time(operation_name="init_roles", log_level="INFO")
async def init_roles(db: AsyncSession) -> None:
    """
    Initialise les rôles par défaut dans la base de données.
    Basé sur la hiérarchie scolaire congolaise.

    Args:
        db (AsyncSession): Session asynchrone de base de données
    """
    logger.info("Initialisation des rôles par défaut...")

    # Définir les rôles et leurs descriptions
    roles_data = [
        (RoleEnum.SUPER_ADMIN, "Administrateur global du système avec accès complet"),
        (RoleEnum.ADMIN, "Administrateur d'une école spécifique"),
        (RoleEnum.PREFET, "Supervise les enseignants et suit leurs prestations"),
        (
            RoleEnum.DIRECTEUR_ETUDES,
            "Élabore les horaires, cherche les manuels, évalue la qualité des enseignants",
        ),
        (
            RoleEnum.DIRECTEUR_DISCIPLINE,
            "Suit la ponctualité et la fréquentation des élèves, gère la discipline",
        ),
        (
            RoleEnum.SECRETAIRE,
            "Gère les données statistiques, les échanges de documents, les communications",
        ),
        (RoleEnum.COMPTABLE, "Gère les finances de l'école"),
        (RoleEnum.TITULAIRE, "Enseignant responsable d'une classe spécifique"),
        (RoleEnum.ENSEIGNANT, "Fait l'appel, évalue les élèves"),
        (RoleEnum.PARENT, "Parent d'élève avec accès aux informations de son enfant"),
        (RoleEnum.ELEVE, "Élève de l'établissement"),
    ]

    # Utilisation d'une transaction asynchrone explicite
    async with db.begin():
        # Créer ou mettre à jour chaque rôle
        for role_enum, description in roles_data:
            # Vérifier si le rôle existe déjà avec syntaxe async
            result = await db.execute(select(Role).where(Role.nom == role_enum))
            role = result.scalars().first()

            if role:
                # Mettre à jour la description si le rôle existe
                role.description = description
            else:
                # Créer un nouveau rôle
                new_role = Role(nom=role_enum, description=description)
                db.add(new_role)

    logger.info("Rôles par défaut initialisés avec succès.")


@measure_execution_time(operation_name="create_default_super_admin", log_level="INFO")
async def create_default_super_admin(
    db: AsyncSession,
    username: str = "admin",
    password: str = "Admin@123",
    email: str = "admin@ecole.cd",
) -> Utilisateur:
    """
    Crée un super administrateur par défaut si aucun n'existe.

    Args:
        db (AsyncSession): Session asynchrone de base de données
        username (str): Nom d'utilisateur pour le super admin
        password (str): Mot de passe du super admin
        email (str): Email du super admin

    Returns:
        User: L'utilisateur super admin créé ou existant
    """
    logger.info("Vérification du super administrateur par défaut...")

    # Vérifier si un super admin existe déjà
    role_result = await db.execute(select(Role).where(Role.nom == RoleEnum.SUPER_ADMIN))
    super_admin_role = role_result.scalars().first()

    if not super_admin_role:
        logger.warning("Rôle Super Admin non trouvé. Initialisation des rôles d'abord.")
        await init_roles(db)
        role_result = await db.execute(
            select(Role).where(Role.nom == RoleEnum.SUPER_ADMIN)
        )
        super_admin_role = role_result.scalars().first()

    # Vérifier si un utilisateur avec ce rôle existe déjà
    from sqlalchemy.orm import selectinload

    # Requête pour trouver les utilisateurs avec le rôle super admin
    user_result = await db.execute(
        select(Utilisateur)
        .options(selectinload(Utilisateur.roles))
        .join(Utilisateur.roles)
        .where(Role.nom == RoleEnum.SUPER_ADMIN)
    )
    existing_super_admin = user_result.scalars().first()

    if existing_super_admin:
        logger.info(
            f"Super administrateur trouvé: {existing_super_admin.nom_utilisateur}"
        )
        return existing_super_admin

    # Créer le super administrateur
    logger.info("Création du super administrateur par défaut...")

    from ..api.auth import get_password_hash

    hashed_password = get_password_hash(password)

    async with db.begin():
        new_super_admin = Utilisateur(
            nom_utilisateur=username,
            email=email,
            mot_de_passe_hash=hashed_password,
            nom_complet="Administrateur Système",
            statut=StatutUtilisateurEnum.ACTIF,
            est_actif=True,
        )

        db.add(new_super_admin)
        await db.flush()  # Pour obtenir l'ID généré

        # Attribuer le rôle de super admin
        new_super_admin.roles.append(super_admin_role)

    # Rafraîchir l'objet pour obtenir toutes les relations
    await db.refresh(new_super_admin)

    logger.info(f"Super administrateur créé avec succès: {username}")
    return new_super_admin


@measure_execution_time(operation_name="init_default_data", log_level="INFO")
async def init_default_data(db: AsyncSession) -> None:
    """
    Initialise la base de données avec les données par défaut.
    Utilise une seule transaction pour toutes les opérations.

    Args:
        db (AsyncSession): Session asynchrone de base de données
    """
    try:
        logger.info("Début de l'initialisation des données par défaut...")

        # Vérifier si les tables existent déjà
        try:
            await db.execute(text("SELECT 1 FROM roles LIMIT 1"))
            tables_exist = True
        except Exception:
            tables_exist = False
            logger.warning(
                "Les tables n'existent pas encore. Utiliser les migrations Alembic."
            )
            return

        if tables_exist:
            # Initialiser les rôles
            await init_roles(db)

            # Créer le super administrateur par défaut
            await create_default_super_admin(db)

            logger.info("Données par défaut initialisées avec succès.")
    except Exception as e:
        logger.error(
            f"Erreur lors de l'initialisation des données par défaut: {str(e)}"
        )
        # Le rollback est géré automatiquement par le context manager
        raise
