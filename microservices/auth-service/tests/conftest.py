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
from app.db.base import Base
from app.db.session import get_db
from app.core.config import settings


# Base de données de test en mémoire
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, 
    connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session")
def event_loop():
    """Créer une boucle d'événements pour les tests async."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
def db_session():
    """Créer une session de base de données de test."""
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    """Créer un client de test FastAPI."""
    def override_get_db():
        try:
            yield db_session
        finally:
            db_session.close()

    app.dependency_overrides[get_db] = override_get_db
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
        "phone": "+1234567890"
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
        "phone": "+1234567891"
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
        "phone": "+1234567892"
    }


@pytest.fixture
def auth_headers():
    """Headers d'authentification pour les tests."""
    from app.core.security import create_access_token
    
    token_data = {"sub": "1", "email": "test@example.com", "role": "parent"}
    token = create_access_token(data=token_data)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers():
    """Headers d'authentification admin pour les tests."""
    from app.core.security import create_access_token
    
    token_data = {"sub": "1", "email": "admin@example.com", "role": "admin"}
    token = create_access_token(data=token_data)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def mock_external_services():
    """Mock automatique des services externes."""
    with pytest.MonkeyPatch().context() as m:
        # Mock Firebase
        m.setattr("app.core.firebase.firebase_admin", Mock())
        
        # Mock email service
        m.setattr("app.services.email.send_email", AsyncMock(return_value=True))
        
        # Mock SMS service
        m.setattr("app.services.sms.send_sms", AsyncMock(return_value=True))
        
        yield
