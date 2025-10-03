"""
Configuration de la base de données pour le service de comptabilité
"""
import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from typing import Dict, Optional, AsyncGenerator
from contextlib import asynccontextmanager

# Base declarative pour les modèles SQLAlchemy
Base = declarative_base()

# Cache des moteurs de base de données par tenant
tenant_engines: Dict[str, create_async_engine] = {}
async_sessionmakers: Dict[str, sessionmaker] = {}

# Récupérer l'URL de la base de données à partir des variables d'environnement
DEFAULT_DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/comptabilite")
DEFAULT_TENANT_ID = os.getenv("DEFAULT_TENANT_ID", "default")

async def get_tenant_db_engine(tenant_id: str):
    """
    Récupère ou crée un moteur de base de données pour un tenant spécifique.
    Pour les bases de données multi-tenant, il peut s'agir de schémas ou de bases de données séparées.
    """
    if tenant_id in tenant_engines:
        return tenant_engines[tenant_id]
    
    # Dans une implémentation complète, vous pourriez rechercher l'URL de la base de données spécifique au tenant
    # Pour l'instant, nous utilisons la même base de données avec des schémas différents ou un filtrage par tenant_id
    database_url = DEFAULT_DATABASE_URL
    
    # Créer un moteur asynchrone
    engine = create_async_engine(
        database_url,
        echo=False,
        pool_pre_ping=True,
        pool_recycle=3600,
    )
    
    tenant_engines[tenant_id] = engine
    
    # Créer un sessionmaker pour ce tenant
    async_sessionmaker = sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async_sessionmakers[tenant_id] = async_sessionmaker
    
    return engine

async def get_async_session(tenant_id: str = DEFAULT_TENANT_ID) -> AsyncGenerator[AsyncSession, None]:
    """
    Générateur de session asynchrone pour un tenant spécifique
    """
    engine = await get_tenant_db_engine(tenant_id)
    async_sessionmaker = async_sessionmakers.get(tenant_id)
    
    if not async_sessionmaker:
        async_sessionmaker = sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
        async_sessionmakers[tenant_id] = async_sessionmaker
    
    async with async_sessionmaker() as session:
        yield session

@asynccontextmanager
async def get_db_session(tenant_id: str = DEFAULT_TENANT_ID) -> AsyncGenerator[AsyncSession, None]:
    """
    Contexte asynchrone pour obtenir une session de base de données
    """
    engine = await get_tenant_db_engine(tenant_id)
    async_sessionmaker = async_sessionmakers.get(tenant_id)
    
    if not async_sessionmaker:
        async_sessionmaker = sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
        async_sessionmakers[tenant_id] = async_sessionmaker
    
    async with async_sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise e

async def get_tenant_id(request) -> str:
    """
    Récupère l'ID du tenant à partir de la requête.
    Cette fonction est utilisée pour les opérations de base de données multi-tenant.
    
    Dans une implémentation complète, cela pourrait être extrait de l'en-tête de la requête,
    du token JWT, ou d'un autre mécanisme d'identification du tenant.
    """
    # Par défaut, utiliser le tenant par défaut
    tenant_id = DEFAULT_TENANT_ID
    
    # Tenter de récupérer le tenant_id du token d'authentification
    # Pour simplifier les tests, nous utilisons le tenant par défaut
    return tenant_id

# Créer un session factory pour faciliter les tests
async_session_factory = sessionmaker(
    lambda: get_tenant_db_engine(DEFAULT_TENANT_ID),
    expire_on_commit=False,
    class_=AsyncSession
)

@asynccontextmanager
async def get_async_session_context(tenant_id: str = DEFAULT_TENANT_ID) -> AsyncGenerator[AsyncSession, None]:
    """
    Contexte asynchrone pour obtenir une session de base de données
    Similaire à get_db_session mais avec un nom différent pour la rétrocompatibilité
    """
    engine = await get_tenant_db_engine(tenant_id)
    async_sessionmaker = async_sessionmakers.get(tenant_id)
    
    if not async_sessionmaker:
        async_sessionmaker = sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
        async_sessionmakers[tenant_id] = async_sessionmaker
    
    async with async_sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise e
