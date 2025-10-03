"""
Tests unitaires pour le service d'authentification.
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch
import jwt
from datetime import datetime, timedelta

from app.main import app
from app.core.config import settings
from app.schemas.auth import UserCreate, UserLogin
from app.models.user import User


client = TestClient(app)


class TestAuthEndpoints:
    """Tests des endpoints d'authentification."""

    def test_health_endpoint(self):
        """Test de l'endpoint de santé."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data

    def test_root_endpoint(self):
        """Test de l'endpoint racine."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "Auth Service"
        assert data["version"] == settings.VERSION

    @patch('app.services.auth.AuthService.create_user')
    def test_register_user_success(self, mock_create_user):
        """Test d'inscription utilisateur réussie."""
        # Mock du service
        mock_user = Mock()
        mock_user.id = 1
        mock_user.email = "test@example.com"
        mock_user.role = "parent"
        mock_create_user.return_value = mock_user

        user_data = {
            "email": "test@example.com",
            "password": "password123",
            "role": "parent",
            "first_name": "Test",
            "last_name": "User"
        }

        response = client.post("/api/v1/auth/register", json=user_data)
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "test@example.com"
        assert "access_token" in data

    def test_register_user_invalid_email(self):
        """Test d'inscription avec email invalide."""
        user_data = {
            "email": "invalid-email",
            "password": "password123",
            "role": "parent",
            "first_name": "Test",
            "last_name": "User"
        }

        response = client.post("/api/v1/auth/register", json=user_data)
        assert response.status_code == 422

    @patch('app.services.auth.AuthService.authenticate_user')
    def test_login_success(self, mock_authenticate):
        """Test de connexion réussie."""
        # Mock du service
        mock_user = Mock()
        mock_user.id = 1
        mock_user.email = "test@example.com"
        mock_user.role = "parent"
        mock_authenticate.return_value = mock_user

        login_data = {
            "email": "test@example.com",
            "password": "password123"
        }

        response = client.post("/api/v1/auth/login", json=login_data)
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    @patch('app.services.auth.AuthService.authenticate_user')
    def test_login_invalid_credentials(self, mock_authenticate):
        """Test de connexion avec identifiants invalides."""
        mock_authenticate.return_value = None

        login_data = {
            "email": "test@example.com",
            "password": "wrongpassword"
        }

        response = client.post("/api/v1/auth/login", json=login_data)
        assert response.status_code == 401
        data = response.json()
        assert data["detail"] == "Invalid credentials"


class TestJWTToken:
    """Tests des fonctionnalités JWT."""

    def test_create_jwt_token(self):
        """Test de création de token JWT."""
        from app.core.security import create_access_token
        
        user_data = {"sub": "1", "email": "test@example.com", "role": "parent"}
        token = create_access_token(data=user_data)
        
        assert token is not None
        assert isinstance(token, str)
        
        # Décoder le token pour vérifier le contenu
        decoded = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        assert decoded["sub"] == "1"
        assert decoded["email"] == "test@example.com"
        assert decoded["role"] == "parent"

    def test_expired_token(self):
        """Test de token expiré."""
        from app.core.security import create_access_token
        
        user_data = {"sub": "1", "email": "test@example.com"}
        # Créer un token avec expiration dans le passé
        expired_token = create_access_token(
            data=user_data, 
            expires_delta=timedelta(minutes=-1)
        )
        
        with pytest.raises(jwt.ExpiredSignatureError):
            jwt.decode(expired_token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


class TestUserValidation:
    """Tests de validation des données utilisateur."""

    def test_user_create_schema_valid(self):
        """Test de validation du schéma UserCreate."""
        user_data = {
            "email": "test@example.com",
            "password": "password123",
            "role": "parent",
            "first_name": "Test",
            "last_name": "User"
        }
        
        user = UserCreate(**user_data)
        assert user.email == "test@example.com"
        assert user.role == "parent"

    def test_user_create_schema_invalid_role(self):
        """Test de validation avec rôle invalide."""
        user_data = {
            "email": "test@example.com",
            "password": "password123",
            "role": "invalid_role",
            "first_name": "Test",
            "last_name": "User"
        }
        
        with pytest.raises(ValueError):
            UserCreate(**user_data)

    def test_password_strength_validation(self):
        """Test de validation de la force du mot de passe."""
        # Mot de passe trop court
        with pytest.raises(ValueError):
            UserCreate(
                email="test@example.com",
                password="123",
                role="parent",
                first_name="Test",
                last_name="User"
            )


class TestAuthMiddleware:
    """Tests du middleware d'authentification."""

    def test_protected_endpoint_without_token(self):
        """Test d'accès à un endpoint protégé sans token."""
        response = client.get("/api/v1/users/me")
        assert response.status_code == 401

    def test_protected_endpoint_with_invalid_token(self):
        """Test d'accès avec token invalide."""
        headers = {"Authorization": "Bearer invalid_token"}
        response = client.get("/api/v1/users/me", headers=headers)
        assert response.status_code == 401

    @patch('app.core.security.verify_token')
    def test_protected_endpoint_with_valid_token(self, mock_verify):
        """Test d'accès avec token valide."""
        # Mock de la vérification du token
        mock_verify.return_value = {"sub": "1", "email": "test@example.com", "role": "parent"}
        
        headers = {"Authorization": "Bearer valid_token"}
        response = client.get("/api/v1/users/me", headers=headers)
        # Note: Ce test dépend de l'implémentation réelle de l'endpoint
        assert response.status_code in [200, 404]  # 404 si l'utilisateur n'existe pas


@pytest.fixture
def mock_db_session():
    """Fixture pour mocker la session de base de données."""
    with patch('app.db.session.get_db') as mock:
        yield mock


@pytest.fixture
def sample_user():
    """Fixture pour un utilisateur de test."""
    return {
        "id": 1,
        "email": "test@example.com",
        "role": "parent",
        "first_name": "Test",
        "last_name": "User",
        "is_active": True
    }
