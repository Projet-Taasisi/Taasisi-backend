"""Configuration de la base de donnu00e9es pour le service de rapports"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings
import logging

# Base pour les modu00e8les SQLAlchemy
Base = declarative_base()

# Configuration du logger
logger = logging.getLogger(settings.SERVICE_NAME)

# URL de la base de donnu00e9es - s'assurer que le pilote asyncpg est utilisu00e9
DATABASE_URL = settings.DATABASE_URL
if not DATABASE_URL.startswith("postgresql+asyncpg://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")

# Cru00e9ation du moteur SQLAlchemy asynchrone
engine = create_async_engine(
    DATABASE_URL,
    echo=False,  # Du00e9sactiver en production
    future=True,
    pool_size=5,
    max_overflow=10,
    pool_timeout=30,
    pool_recycle=1800,
)

# Cru00e9ation de la session asynchrone
AsyncSessionLocal = sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db():
    """Gu00e9nu00e9rateur de session pour les du00e9pendances FastAPI"""
    session = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception as e:
        await session.rollback()
        logger.error(f"Database session error: {str(e)}")
        raise
    finally:
        await session.close()


async def init_db():
    """Initialisation de la base de donnu00e9es"""
    async with engine.begin() as conn:
        # Cru00e9er les tables si elles n'existent pas
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created successfully")
