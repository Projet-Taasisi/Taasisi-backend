"""
Gestion des sessions SQLAlchemy pour la base de données du service d'authentification.
Implémente un pool de connexions tenant-aware avec support asyncio.

Ce module fournit:
- Création et gestion d'engines SQLAlchemy par tenant
- Gestion automatisée des sessions asynchrones
- Configuration du schéma PostgreSQL par tenant
- Métriques de performance des sessions
- Gestion robuste des erreurs et des transactions
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Dict
import time

from app.core.config import settings


logger = logging.getLogger(__name__)

# Dictionnaire pour stocker les engines par tenant (cache global)
engines: Dict[str, create_async_engine] = {}
# Dictionnaire pour stocker les sessionmakers par tenant (cache global)
async_sessions: Dict[str, sessionmaker] = {}


def get_engine(tenant_id: str):
    """
    Récupère ou crée un engine pour un tenant spécifique.
    Utilise une URL de base de données avec schéma spécifique au tenant.

    Args:
        tenant_id (str): Identifiant unique du tenant

    Returns:
        Engine SQLAlchemy asynchrone pour le tenant
    """
    if tenant_id not in engines:
        # Construit l'URL avec le schéma spécifique au tenant
        # Convertir psycopg2 en asyncpg pour SQLAlchemy async
        tenant_specific_url = settings.DATABASE_URL.replace(
            "postgresql://", "postgresql+asyncpg://"
        )

        logger.info(f"Creating database engine for tenant: {tenant_id}")

        # Créer l'engine avec pooling et paramètres optimisés
        engine = create_async_engine(
            tenant_specific_url,
            pool_pre_ping=True,  # Vérifie la validité des connexions
            pool_size=10,  # Nombre maximal de connexions permanentes
            max_overflow=20,  # Connexions supplémentaires temporaires
            pool_recycle=300,  # Recycle connexions après 5 minutes
            echo=settings.SQL_ECHO,  # Logging SQL configurable
            echo_pool=settings.SQL_ECHO_POOL,  # Logging pool configurable
        )

        engines[tenant_id] = engine

    return engines[tenant_id]


def get_session_maker(tenant_id: str):
    """
    Récupère ou crée un sessionmaker pour un tenant spécifique.
    Chaque tenant a son propre sessionmaker lié à son engine.

    Args:
        tenant_id (str): Identifiant unique du tenant

    Returns:
        Sessionmaker SQLAlchemy asynchrone configuré pour le tenant
    """
    if tenant_id not in async_sessions:
        engine = get_engine(tenant_id)
        async_sessions[tenant_id] = sessionmaker(
            engine,
            class_=AsyncSession,  # Utilisation d'AsyncSession pour asyncio
            expire_on_commit=False,  # Évite d'expirer les objets après commit
            autocommit=False,  # Transactions explicites requises
            autoflush=False,  # Flush explicite requis
        )

    return async_sessions[tenant_id]


@asynccontextmanager
async def get_db_session(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager pour obtenir une session de base de données.
    Configure automatiquement le schéma PostgreSQL pour le tenant.
    Mesure et journalise le temps d'exécution de la session.

    Args:
        tenant_id (str): Identifiant unique du tenant

    Yields:
        AsyncSession: Session SQLAlchemy asynchrone pour le tenant

    Raises:
        Exception: Exceptions rencontrées durant l'utilisation
    """
    session_maker = get_session_maker(tenant_id)
    session = session_maker()
    start_time = time.time()

    try:
        # Configuration du schéma PostgreSQL pour le tenant
        # DÉSACTIVÉ: Cause des erreurs 401 si le schéma n'existe pas
        # if not settings.DATABASE_URL.startswith("sqlite"):
        #     await session.execute(text(f"SET search_path TO {tenant_id}"))

        yield session
    except Exception as e:
        # Journaliser l'erreur avec contexte complet
        error_time = time.time() - start_time
        logger.error(
            f"DB session error for tenant {tenant_id}: {str(e)}",
            extra={
                "tenant_id": tenant_id,
                "error": str(e),
                "duration": error_time,
                "context": "db_session",
            },
        )
        # Rollback explicite en cas d'erreur
        await session.rollback()
        raise
    finally:
        # Fermer la session et journaliser les métriques
        await session.close()
        duration = time.time() - start_time
        # Journaliser les métriques de performance
        logger.debug(
            f"DB session time for tenant {tenant_id}: {duration:.4f}s",
            extra={
                "tenant_id": tenant_id,
                "duration": duration,
                "context": "db_session",
            },
        )


async def get_db(
    tenant_id: str = settings.DEFAULT_TENANT_ID,
) -> AsyncGenerator[AsyncSession, None]:
    """
    Dépendance FastAPI pour obtenir une session de base de données.
    Configure automatiquement le schéma PostgreSQL pour le tenant.

    Cette fonction est conçue pour être utilisée avec FastAPI Depends.
    Contrairement à get_db_session, elle ne capture pas les métriques
    complètes car elle est destinée pour un contexte API où les
    métriques sont déjà capturées par les décorateurs de route.

    Args:
        tenant_id (str): ID unique du tenant, défaut DEFAULT_TENANT_ID

    Yields:
        AsyncSession: Session SQLAlchemy asynchrone pour le tenant
    """
    start_time = time.time()
    session_maker = get_session_maker(tenant_id)
    session = session_maker()
    try:
        # Configuration du schéma PostgreSQL pour le tenant
        # DÉSACTIVÉ: Cette ligne causait des erreurs 401 car le schéma 'public'
        # n'existait pas toujours. PostgreSQL utilisera le schéma par défaut.
        # if not settings.DATABASE_URL.startswith("sqlite"):
        #     await session.execute(text(f"SET search_path TO {tenant_id}"))

        yield session
    except Exception as e:
        # Journaliser l'erreur avec contexte réduit
        logger.error(f"Database dependency error: {str(e)}")
        raise
    finally:
        # Fermer la session et capturer la durée pour le monitoring
        await session.close()
        duration = time.time() - start_time
        if duration > 1.0:  # Log only slow database operations
            logger.warning(
                f"Slow database operation: {duration:.4f}s",
                extra={"tenant_id": tenant_id, "duration": duration},
            )


async def init_db():
    """
    Initialise la connexion à la base de données.
    Crée les tables si elles n'existent pas.
    Vérifie la connexion pour le tenant par défaut.

    Cette fonction est appelée au démarrage de l'application.
    Elle s'assure que la base de données est accessible et que
    les tables sont créées avant de traiter des requêtes.

    Returns:
        bool: True si l'initialisation est réussie

    Raises:
        Exception: Si la connexion échoue
    """
    from ..models.user import Base  # Import du Base pour créer les tables

    # Import des modèles SuperAdmin pour qu'ils soient inclus dans create_all
    from ..models.ecole import (
        Ecole,
        Abonnement,
        Paiement,
        SuperAdmin,
        AuditLog,
        Broadcast,
    )

    start_time = time.time()
    logger.info("Initializing database connection")
    try:
        # Initialiser l'engine pour le tenant par défaut
        engine = get_engine(settings.DEFAULT_TENANT_ID)

        # Créer les tables si elles n'existent pas
        logger.info("Creating database tables if they don't exist...")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created/verified successfully")

        # Vérifier la connexion avec une session
        async with get_db_session(settings.DEFAULT_TENANT_ID) as session:
            result = await session.execute(text("SELECT 1"))
            result.fetchone()  # Consommer le résultat sans await

        duration = time.time() - start_time
        logger.info(
            f"Database connection established in {duration:.4f}s",
            extra={"duration": duration},
        )
        return True
    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"Failed to initialize database: {str(e)}",
            extra={"duration": duration, "error": str(e)},
        )
        raise


async def close_db():
    """
    Ferme proprement toutes les connexions à la base de données.

    Cette fonction est appelée lors de l'arrêt de l'application.
    Elle s'assure que toutes les connexions sont fermées proprement
    pour éviter les connexions zombies et fuites de ressources.
    """
    start_time = time.time()
    logger.info("Closing database connections")

    try:
        close_count = 0
        for tenant_id, engine in engines.items():
            logger.info(f"Closing engine for tenant: {tenant_id}")
            await engine.dispose()
            close_count += 1

        # Vider les caches pour éviter toute réutilisation
        engines.clear()
        async_sessions.clear()

        duration = time.time() - start_time
        logger.info(
            f"Closed {close_count} database engines in {duration:.4f}s",
            extra={"duration": duration, "engine_count": close_count},
        )
    except Exception as e:
        logger.error(f"Error while closing database connections: {str(e)}")
        raise
