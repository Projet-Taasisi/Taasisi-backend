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
import os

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
        (
            RoleEnum.SUPER_ADMINISTRATEUR,
            "Administrateur global du système avec accès complet",
        ),
        (RoleEnum.ADMINISTRATEUR, "Administrateur d'une école spécifique"),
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

    db.add_all([]) # dummy add to ensure objects are tracked if needed, though add() was used
    await db.flush()
    logger.info("Rôles par défaut initialisés.")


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
    role_result = await db.execute(
        select(Role).where(Role.nom == RoleEnum.SUPER_ADMINISTRATEUR)
    )
    super_admin_role = role_result.scalars().first()

    if not super_admin_role:
        logger.error("Rôle Super Admin non trouvé même après initialisation.")
        raise ValueError("Rôle Super Admin non trouvé")
        role_result = await db.execute(
            select(Role).where(Role.nom == RoleEnum.SUPER_ADMINISTRATEUR)
        )
        super_admin_role = role_result.scalars().first()

    # Vérifier si un utilisateur avec ce rôle existe déjà
    from sqlalchemy.orm import selectinload

    # Requête pour trouver les utilisateurs avec le rôle super admin
    user_result = await db.execute(
        select(Utilisateur)
        .options(selectinload(Utilisateur.roles))
        .join(Utilisateur.roles)
        .where(Role.nom == RoleEnum.SUPER_ADMINISTRATEUR)
    )
    existing_super_admin = user_result.scalars().first()

    if existing_super_admin:
        logger.info(
            f"Super administrateur trouvé par rôle: {existing_super_admin.nom_utilisateur}"
        )
    else:
        # Si aucun utilisateur n'a le rôle super-admin, vérifier si l'utilisateur "admin" existe déjà par son nom ou email
        # pour éviter des erreurs de contrainte unique lors de la création
        user_by_name_result = await db.execute(
            select(Utilisateur)
            .options(selectinload(Utilisateur.roles))
            .where((Utilisateur.nom_utilisateur == username) | (Utilisateur.email == email))
        )
        existing_user = user_by_name_result.scalars().first()

        if existing_user:
            logger.info(f"Utilisateur trouvé par nom/email: {existing_user.nom_utilisateur}. Assignation du rôle super-admin.")
            existing_super_admin = existing_user
            # Vérifier si le rôle est déjà assigné (ne devrait pas arriver si le premier check a échoué, mais par sécurité)
            if super_admin_role not in existing_super_admin.roles:
                existing_super_admin.roles.append(super_admin_role)
        
    if existing_super_admin:
        # S'assurer que le compte est actif
        modified = False
        if (
            not existing_super_admin.est_actif
            or existing_super_admin.statut != StatutUtilisateurEnum.ACTIF
        ):
            existing_super_admin.est_actif = True
            existing_super_admin.statut = StatutUtilisateurEnum.ACTIF
            modified = True
            logger.info("Compte super-admin réactivé.")

        # Optionnel: Réinitialisation forcée si variable d'env présente
        if os.getenv("RESET_ADMIN_PASSWORD", "false").lower() == "true":
            from ..api.auth import get_password_hash

            existing_super_admin.mot_de_passe_hash = get_password_hash(password)
            modified = True
            logger.warning("MOT DE PASSE ADMIN RÉINITIALISÉ VIA RESET_ADMIN_PASSWORD.")

        if modified:
            db.add(existing_super_admin)

        return existing_super_admin

    # Créer le super administrateur
    logger.info("Création du super administrateur par défaut...")

    from ..api.auth import get_password_hash

    hashed_password = get_password_hash(password)

    new_super_admin = Utilisateur(
        nom_utilisateur=username,
        email=email,
        mot_de_passe_hash=hashed_password,
        nom_complet="Administrateur Système",
        statut=StatutUtilisateurEnum.ACTIF,
        est_actif=True,
        roles=[super_admin_role],  # Accès direct lors de l'initialisation
    )

    db.add(new_super_admin)
    await db.flush()  # Pour obtenir l'ID généré

    logger.info(f"Super administrateur créé dans la session: {username}")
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
            logger.warning("Les tables n'existent pas encore. Création des tables...")
            try:
                # Créer les tables au démarrage si elles manquent
                from ..models.user import Base

                engine = db.get_bind()
                async with engine.begin() as conn:

                    def create_all(sync_conn):
                        Base.metadata.create_all(sync_conn)

                    await conn.run_sync(create_all)
                tables_exist = True
                logger.info("Tables créées avec succès.")
            except Exception as e:
                logger.error(f"Erreur lors de la création automatique des tables: {e}")
                return

        if tables_exist:
            # Initialiser les rôles et le super admin
            await init_roles(db)
            await create_default_super_admin(db)

            # Commit unique pour toute l'initialisation
            await db.commit()
            logger.info("Données par défaut initialisées avec succès.")
    except Exception as e:
        logger.error(
            f"Erreur lors de l'initialisation des données par défaut: {str(e)}"
        )
        await db.rollback()
        raise
