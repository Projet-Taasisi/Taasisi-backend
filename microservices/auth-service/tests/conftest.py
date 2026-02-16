"""
Configuration pytest pour les tests du service d'authentification.
"""

import pytest
import asyncio
from typing import Generator
from unittest.mock import Mock, AsyncMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.main import app
from app.models.user import Base
from app.db.session import get_db
from app.core.config import settings


from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool

# Base de données de test en mémoire (Asynchrone)
SQLALCHEMY_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = async_sessionmaker(
    autocommit=False, autoflush=False, bind=engine, expire_on_commit=False
)


@pytest.fixture(scope="session")
def event_loop():
    """Créer une boucle d'événements pour les tests async."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
async def db_session():
    """Créer une session de base de données de test asynchrone."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestingSessionLocal() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture(scope="function")
def client(db_session, mock_redis, mock_rabbitmq):
    """Créer un client de test FastAPI avec authentification bypassée."""
    from app.api.users import get_current_user
    from app.api.superadmin import verify_superadmin_level
    from app.core.security import oauth2_scheme
    from app.models.ecole import SuperAdminLevelEnum
    from unittest.mock import MagicMock

    async def override_get_db():
        yield db_session

    mock_user = MagicMock(id=1, email="admin@taasisi.com", nom_utilisateur="admin")
    mock_sa = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

    # Nuclear Overrides
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[verify_superadmin_level] = lambda: mock_sa
    app.dependency_overrides[oauth2_scheme] = lambda: "mock_token"

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def mock_redis():
    """Mock Redis pour les tests."""
    redis_mock = AsyncMock()
    redis_mock.get.return_value = None
    redis_mock.set.return_value = True
    redis_mock.delete.return_value = True
    redis_mock.exists.return_value = False
    return redis_mock


@pytest.fixture
def mock_rabbitmq():
    """Mock RabbitMQ pour les tests."""
    rabbitmq_mock = AsyncMock()
    rabbitmq_mock.publish.return_value = True
    return rabbitmq_mock


@pytest.fixture
def sample_user_data():
    """Données d'utilisateur de test."""
    return {
        "email": "test@example.com",
        "password": "password123",
        "role": "parent",
        "first_name": "Test",
        "last_name": "User",
        "phone": "+1234567890",
    }


@pytest.fixture
def sample_teacher_data():
    """Données d'enseignant de test."""
    return {
        "email": "teacher@example.com",
        "password": "password123",
        "role": "teacher",
        "first_name": "Teacher",
        "last_name": "Example",
        "phone": "+1234567891",
    }


@pytest.fixture
def sample_admin_data():
    """Données d'administrateur de test."""
    return {
        "email": "admin@example.com",
        "password": "password123",
        "role": "admin",
        "first_name": "Admin",
        "last_name": "User",
        "phone": "+1234567892",
    }


@pytest.fixture
def auth_headers():
    """Headers d'authentification pour les tests."""
    from app.core.security import creer_jeton
    from datetime import datetime, timezone, timedelta

    now = datetime.now(timezone.utc)
    token_data = {
        "sub": "1",
        "user_id": 1,
        "username": "testuser",
        "email": "test@example.com",
        "role": "parent",
        "roles": ["parent"],
        "type": "access",
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    token = creer_jeton(payload=token_data)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers():
    """Headers d'authentification admin pour les tests."""
    from app.core.security import creer_jeton
    from datetime import datetime, timezone, timedelta

    now = datetime.now(timezone.utc)
    token_data = {
        "sub": "1",
        "user_id": 1,
        "username": "admin",
        "email": "admin@example.com",
        "role": "admin",
        "roles": ["admin", "SUPERADMIN"],
        "type": "access",
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    token = creer_jeton(payload=token_data)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def mock_external_services():
    """Mock automatique des services externes."""
    with pytest.MonkeyPatch().context() as m:
        # Mock Firebase
        m.setattr("app.core.firebase.firebase_admin", Mock())

        # Mock email service
        m.setattr(
            "app.services.email_providers.SendGridEmailProvider.send_email",
            AsyncMock(return_value=Mock(success=True, status=Mock(value="sent"))),
        )

        # Mock WhatsApp service
        m.setattr(
            "app.services.whatsapp_provider.WhatsAppBusinessProvider.send_password_reset_message",
            AsyncMock(return_value=Mock(success=True)),
        )

        yield
