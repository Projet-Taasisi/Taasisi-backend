"""
Configuration de la base de données pour le service d'évaluation
Inclut la prise en charge multi-tenant et l'architecture asynchrone
"""
from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
import os
from contextvars import ContextVar
from typing import Optional, AsyncGenerator
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Variable de contexte pour stocker l'ID du tenant actif
tenant_context_var: ContextVar[Optional[str]] = ContextVar("tenant_id", default=None)

# Récupérer l'URL de connexion à la base de données depuis les variables d'environnement
DATABASE_URL = os.getenv(
    "DATABASE_URL", 
    "postgresql://postgres:evaluation_password@localhost:5432/evaluation_db"
)

# URL asynchrone pour PostgreSQL
ASYNC_DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")

# Créer le moteur SQLAlchemy synchrone (pour les migrations)
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # Vérifier la connexion avant utilisation
    echo=os.getenv("SQL_ECHO", "").lower() == "true"  # Afficher les requêtes SQL en mode développement
)

# Créer le moteur SQLAlchemy asynchrone
if "sqlite" in ASYNC_DATABASE_URL:
    # Configuration pour SQLite (pas de pool_size/max_overflow)
    async_engine = create_async_engine(
        ASYNC_DATABASE_URL,
        echo=os.getenv("SQL_ECHO", "").lower() == "true"
    )
else:
    # Configuration pour PostgreSQL
    async_engine = create_async_engine(
        ASYNC_DATABASE_URL,
        pool_pre_ping=True,
        echo=os.getenv("SQL_ECHO", "").lower() == "true",
        pool_size=20,
        max_overflow=0
    )

# Créer une session locale synchrone (pour compatibilité)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Créer une session locale asynchrone
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# Base pour les modèles déclaratifs
Base = declarative_base()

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
@event.listens_for(Session, "do_orm_execute")
def _add_tenant_filters(execute_state):
    """
    Ajoute automatiquement un filtre tenant_id à toutes les requêtes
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

# Fonction pour obtenir une session de base de données synchrone (legacy)
def get_db():
    """
    Génère une session de base de données synchrone et garantit sa fermeture après utilisation
    Utilisée comme dépendance dans les endpoints FastAPI (legacy)
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Fonction pour obtenir une session de base de données asynchrone
async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Génère une session de base de données asynchrone et garantit sa fermeture après utilisation
    Utilisée comme dépendance dans les endpoints FastAPI asynchrones
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

# Fonction pour obtenir une session de base de données avec un tenant spécifique (synchrone)
def get_tenant_db(tenant_id: str):
    """
    Génère une session de base de données synchrone avec un tenant spécifique défini
    """
    # Définir le tenant_id dans le contexte
    set_tenant_id(tenant_id)
    
    # Générer la session
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Fonction pour obtenir une session de base de données asynchrone avec un tenant spécifique
async def get_async_tenant_db(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """
    Génère une session de base de données asynchrone avec un tenant spécifique défini
    """
    # Définir le tenant_id dans le contexte
    set_tenant_id(tenant_id)
    
    # Générer la session asynchrone
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


# Fonctions d'initialisation et de fermeture pour la compatibilité
async def init_db():
    """
    Initialise la base de données (pour compatibilité avec main.py)
    """
    pass

async def close_db():
    """
    Ferme les connexions à la base de données (pour compatibilité avec main.py)
    """
    await async_engine.dispose()
