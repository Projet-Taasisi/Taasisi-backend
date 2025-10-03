"""Configuration de la base de donnu00e9es asynchrone pour le service d'u00e9valuation

Utilise asyncpg comme pilote de base de donnu00e9es et SQLAlchemy pour l'ORM avec support asynchrone
Inclut la prise en charge multi-tenant
"""
import os
import logging
from contextvars import ContextVar
from typing import Optional, AsyncGenerator

from sqlalchemy.ext.asyncio import (
    create_async_engine, 
    AsyncSession,
    async_sessionmaker,
    AsyncEngine
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_scoped_session
from sqlalchemy.sql import Select
from asyncio import current_task
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration du logger
logger = logging.getLogger("evaluation-service.database")

# Variable de contexte pour stocker l'ID du tenant actif
tenant_context_var: ContextVar[Optional[str]] = ContextVar("tenant_id", default=None)

# Ru00e9cupu00e9rer l'URL de connexion u00e0 la base de donnu00e9es depuis les variables d'environnement
# Conversion vers une URL compatible asyncpg
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:evaluation_password@localhost:5432/evaluation_db"
).replace("postgresql://", "postgresql+asyncpg://")

# Cru00e9er le moteur SQLAlchemy asynchrone
engine = create_async_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # Vu00e9rifier la connexion avant utilisation
    echo=os.getenv("SQL_ECHO", "").lower() == "true",  # Afficher les requu00eates SQL en mode du00e9veloppement
    pool_size=10,  # Taille du pool de connexions
    max_overflow=20,  # Nombre max de connexions supplu00e9mentaires en cas de forte charge
    pool_timeout=30,  # Timeout pour obtenir une connexion du pool
    pool_recycle=300,  # Recycler les connexions apru00e8s 5 minutes
)

# Cru00e9er une session asynchrone
async_session_factory = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession
)

# Base pour les modu00e8les du00e9claratifs
Base = declarative_base()

# Fonction pour du00e9finir le tenant_id dans le contexte
def set_tenant_id(tenant_id: str) -> None:
    """
    Du00e9finit l'ID du tenant dans le contexte de l'application
    """
    tenant_context_var.set(tenant_id)

# Fonction pour obtenir le tenant_id du contexte
def get_tenant_id() -> Optional[str]:
    """
    Ru00e9cupu00e8re l'ID du tenant du contexte de l'application
    """
    return tenant_context_var.get()

# Fonction pour obtenir une session de base de donnu00e9es asynchrone
async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Gu00e9nu00e8re une session de base de donnu00e9es asynchrone et garantit sa fermeture apru00e8s utilisation
    Utilisu00e9e comme du00e9pendance dans les endpoints FastAPI
    """
    session = async_session_factory()
    try:
        yield session
    finally:
        await session.close()

# Fonction pour obtenir une session de base de donnu00e9es avec un tenant spu00e9cifique
async def get_tenant_async_db(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Gu00e9nu00e8re une session de base de donnu00e9es asynchrone avec un tenant spu00e9cifique du00e9fini
    """
    # Du00e9finir le tenant_id dans le contexte
    set_tenant_id(tenant_id)
    
    # Gu00e9nu00e9rer la session
    session = async_session_factory()
    try:
        yield session
    finally:
        await session.close()

# Filtrage par tenant pour les requu00eates asynchrones
# Cette partie est plus complexe avec l'API async et nu00e9cessite une approche diffu00e9rente
# Voici une fonction utilitaire pour ajouter le filtre de tenant aux requu00eates
async def add_tenant_filter_to_query(query, model):
    """
    Ajoute un filtre tenant_id u00e0 une requu00eate asynchrone si le modu00e8le a un attribut tenant_id
    et qu'un tenant_id est du00e9fini dans le contexte
    
    Args:
        query: La requu00eate SQLAlchemy
        model: Le modu00e8le SQLAlchemy
        
    Returns:
        La requu00eate modifiu00e9e avec le filtre tenant_id
    """
    if hasattr(model, "tenant_id"):
        tenant_id = get_tenant_id()
        if tenant_id is not None:
            return query.filter(model.tenant_id == tenant_id)
    return query

# Fonction de nettoyage pour fermer la connexion au moteur lors de l'arru00eat de l'application
async def close_db_connection():
    """
    Ferme proprement les connexions u00e0 la base de donnu00e9es lors de l'arru00eat de l'application
    """
    logger.info("Fermeture des connexions u00e0 la base de donnu00e9es...")
    await engine.dispose()
    logger.info("Connexions u00e0 la base de donnu00e9es fermu00e9es")
