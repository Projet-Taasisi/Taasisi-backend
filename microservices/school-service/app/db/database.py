"""
Configuration de la base de données pour le service de gestion des écoles.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Charger les variables d'environnement
load_dotenv()

# --- Configuration Synchrone (pour les parties non encore migrées) ---
SYNC_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:school_password@localhost:5432/school_db",
)
engine = create_engine(
    SYNC_DATABASE_URL,
    pool_pre_ping=True,
    echo=os.getenv("SQL_ECHO", "").lower() == "true",
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# --- Configuration Asynchrone ---
# --- Configuration Asynchrone ---
ASYNC_DATABASE_URL = os.getenv("ASYNC_DATABASE_URL")
if not ASYNC_DATABASE_URL:
    # Si non défini, on tente de le dériver de DATABASE_URL
    if SYNC_DATABASE_URL and SYNC_DATABASE_URL.startswith("postgresql://"):
        ASYNC_DATABASE_URL = SYNC_DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")
    else:
        # Fallback par défaut
        ASYNC_DATABASE_URL = "postgresql+asyncpg://postgres:school_password@localhost:5432/school_db"
async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=os.getenv("SQL_ECHO", "").lower() == "true",
)
AsyncSessionLocal = sessionmaker(
    bind=async_engine, 
    class_=AsyncSession, 
    expire_on_commit=False
)

# Base pour les modèles déclaratifs
Base = declarative_base()


# Dépendance pour la session de base de données synchrone
def get_db():
    """
    Génère une session de base de données et garantit sa fermeture.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Dépendance pour la session de base de données asynchrone
async def get_async_db() -> AsyncSession:
    """
    Génère une session de base de données asynchrone.
    """
    async with AsyncSessionLocal() as session:
        yield session
