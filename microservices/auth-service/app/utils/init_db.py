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

    db.add_all(
        []
    )  # dummy add to ensure objects are tracked if needed, though add() was used
    await db.flush()
    logger.info("Rôles par défaut initialisés.")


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
            # Initialiser les rôles par défaut
            await init_roles(db)

            # Commit unique pour toute l'initialisation
            await db.commit()
            logger.info("Données par défaut initialisées avec succès.")
    except Exception as e:
        logger.error(
            f"Erreur lors de l'initialisation des données par défaut: {str(e)}"
        )
        await db.rollback()
        raise
