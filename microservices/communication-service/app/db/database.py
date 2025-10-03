"""
Configuration de la base de données pour le service de communication
Inclut la prise en charge multi-tenant
"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import event
import os
import logging
from contextvars import ContextVar
from typing import Optional, Dict, AsyncGenerator, Any
from dotenv import load_dotenv

from app.core.config import settings

# Configurer le logger
logger = logging.getLogger(__name__)

# Charger les variables d'environnement
load_dotenv()

# Variable de contexte pour stocker l'ID du tenant actif
tenant_context_var: ContextVar[Optional[str]] = ContextVar("tenant_id", default=None)

# Base pour les modèles déclaratifs
Base = declarative_base()

# Dictionnaire pour stocker les engines par tenant
tenant_engines: Dict[str, Any] = {}

# Fonction pour définir le tenant_id dans le contexte
def set_tenant_id(tenant_id: str) -> None:
    """
    Définit l'ID du tenant dans le contexte de l'application
    """
    tenant_context_var.set(tenant_id)

# Fonction pour obtenir le tenant_id du contexte
def get_tenant_id() -> Optional[str]:
    """
    Récupère l'ID du tenant du contexte de l'application
    """
    return tenant_context_var.get()

# Middleware SQLAlchemy pour filtrer les requêtes par tenant_id
# Cette fonction est maintenue ici pour référence mais nous utilisons maintenant 
# une approche différente avec SQLAlchemy async
# @event.listens_for(AsyncSession, "do_orm_execute")
async def _add_tenant_filters(execute_state):
    """
    Ajoute automatiquement un filtre tenant_id à toutes les requêtes
    Cette fonction est adaptée pour l'utilisation asynchrone
    """
    # Ignorer pour les modèles qui n'ont pas de colonne tenant_id
    if not hasattr(execute_state.statement.table, "tenant_id"):
        return
    
    # Ignorer si la requête a explicitement désactivé le filtrage automatique
    if execute_state.execution_options.get("exclude_tenant_id", False):
        return
    
    # Récupérer le tenant_id du contexte
    tenant_id = get_tenant_id()
    if tenant_id is None:
        return
    
    # Ajouter le filtre tenant_id
    execute_state.statement = execute_state.statement.where(
        execute_state.statement.table.tenant_id == tenant_id
    )

# Fonction pour obtenir une session de base de données
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Génère une session de base de données asynchrone et garantit sa fermeture après utilisation
    Utilisée comme dépendance dans les endpoints FastAPI
    """
    from app.db.session import get_db_session
    
    async with get_db_session() as session:
        yield session

# Fonction pour obtenir une session de base de données avec un tenant spécifique
async def get_tenant_db(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Génère une session de base de données asynchrone avec un tenant spécifique défini
    """
    # Définir le tenant_id dans le contexte
    set_tenant_id(tenant_id)
    
    # Générer la session avec le tenant spécifique
    from app.db.session import get_tenant_db_session
    
    async with get_tenant_db_session(tenant_id) as session:
        yield session


async def get_tenant_db_engine(tenant_id: str):
    """
    Obtient un engine SQLAlchemy pour un tenant spécifique
    Réutilise un engine existant ou en crée un nouveau si nécessaire
    """
    from app.db.session import get_engine_for_tenant
    
    # Utiliser la fonction de session.py pour obtenir l'engine pour ce tenant
    engine = await get_engine_for_tenant(tenant_id)
    tenant_engines[tenant_id] = engine
    return engine


async def init_db():
    """
    Initialise la connexion à la base de données
    Cette fonction délègue l'initialisation à la fonction dans session.py
    """
    from app.db.session import init_db as init_db_session
    
    try:
        # Utiliser la fonction d'initialisation de session.py
        success = await init_db_session()
        if success:
            logger.info("Base de données initialisée avec succès")
        else:
            logger.error("Erreur lors de l'initialisation de la base de données")
        return success
    except Exception as e:
        logger.error(f"Exception lors de l'initialisation de la base de données: {str(e)}")
        return False


async def close_db():
    """
    Ferme toutes les connexions à la base de données
    Cette fonction délègue la fermeture à la fonction dans session.py
    """
    from app.db.session import close_db as close_db_session
    
    try:
        # Fermer tous les engines par tenant (sauvegardés localement dans ce module)
        for tenant_id, engine in tenant_engines.items():
            await engine.dispose()
        
        # Utiliser la fonction de fermeture de session.py pour l'engine principal
        await close_db_session()
        logger.info("Toutes les connexions à la base de données ont été fermées avec succès")
        return True
    except Exception as e:
        logger.error(f"Erreur lors de la fermeture des connexions à la base de données: {str(e)}")
        return False
