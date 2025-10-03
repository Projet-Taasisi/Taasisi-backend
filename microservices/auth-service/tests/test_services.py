"""
Tests unitaires pour les services du module d'authentification.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta

from app.services.auth import AuthService
from app.services.user import UserService
from app.core.security import verify_password, get_password_hash
from app.models.user import User
from app.schemas.auth import UserCreate, UserLogin


class TestAuthService:
    """Tests du service d'authentification."""

    @pytest.fixture
    def auth_service(self, db_session):
        """Fixture du service d'authentification."""
        return AuthService(db_session)

    @pytest.fixture
    def mock_user(self):
        """Mock d'un utilisateur."""
        user = Mock(spec=User)
        user.id = 1
        user.email = "test@example.com"
        user.hashed_password = get_password_hash("password123")
        user.role = "parent"
        user.is_active = True
        user.created_at = datetime.utcnow()
        return user

    async def test_authenticate_user_success(self, auth_service, mock_user, db_session):
        """Test d'authentification utilisateur réussie."""
        # Mock de la requête DB
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        result = await auth_service.authenticate_user("test@example.com", "password123")
        
        assert result is not None
        assert result.email == "test@example.com"
        assert result.role == "parent"

    async def test_authenticate_user_wrong_password(self, auth_service, mock_user, db_session):
        """Test d'authentification avec mauvais mot de passe."""
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        result = await auth_service.authenticate_user("test@example.com", "wrongpassword")
        
        assert result is None

    async def test_authenticate_user_not_found(self, auth_service, db_session):
        """Test d'authentification utilisateur inexistant."""
        db_session.query.return_value.filter.return_value.first.return_value = None
        
        result = await auth_service.authenticate_user("notfound@example.com", "password123")
        
        assert result is None

    async def test_create_user_success(self, auth_service, db_session, sample_user_data):
        """Test de création d'utilisateur réussie."""
        # Mock de la vérification d'existence
        db_session.query.return_value.filter.return_value.first.return_value = None
        
        user_create = UserCreate(**sample_user_data)
        result = await auth_service.create_user(user_create)
        
        assert result is not None
        db_session.add.assert_called_once()
        db_session.commit.assert_called_once()

    async def test_create_user_already_exists(self, auth_service, mock_user, db_session, sample_user_data):
        """Test de création d'utilisateur déjà existant."""
        # Mock utilisateur existant
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        user_create = UserCreate(**sample_user_data)
        
        with pytest.raises(ValueError, match="Email already registered"):
            await auth_service.create_user(user_create)

    @patch('app.services.auth.send_verification_email')
    async def test_send_verification_email(self, mock_send_email, auth_service, mock_user):
        """Test d'envoi d'email de vérification."""
        mock_send_email.return_value = True
        
        result = await auth_service.send_verification_email(mock_user)
        
        assert result is True
        mock_send_email.assert_called_once_with(mock_user.email, mock_user.id)


class TestUserService:
    """Tests du service utilisateur."""

    @pytest.fixture
    def user_service(self, db_session):
        """Fixture du service utilisateur."""
        return UserService(db_session)

    async def test_get_user_by_id(self, user_service, mock_user, db_session):
        """Test de récupération d'utilisateur par ID."""
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        result = await user_service.get_user_by_id(1)
        
        assert result is not None
        assert result.id == 1
        assert result.email == "test@example.com"

    async def test_get_user_by_email(self, user_service, mock_user, db_session):
        """Test de récupération d'utilisateur par email."""
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        result = await user_service.get_user_by_email("test@example.com")
        
        assert result is not None
        assert result.email == "test@example.com"

    async def test_update_user_profile(self, user_service, mock_user, db_session):
        """Test de mise à jour du profil utilisateur."""
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        update_data = {
            "first_name": "Updated",
            "last_name": "Name"
        }
        
        result = await user_service.update_user_profile(1, update_data)
        
        assert result is not None
        db_session.commit.assert_called_once()

    async def test_deactivate_user(self, user_service, mock_user, db_session):
        """Test de désactivation d'utilisateur."""
        db_session.query.return_value.filter.return_value.first.return_value = mock_user
        
        result = await user_service.deactivate_user(1)
        
        assert result is True
        assert mock_user.is_active is False
        db_session.commit.assert_called_once()

    async def test_get_users_by_role(self, user_service, db_session):
        """Test de récupération d'utilisateurs par rôle."""
        mock_users = [Mock(role="parent"), Mock(role="parent")]
        db_session.query.return_value.filter.return_value.all.return_value = mock_users
        
        result = await user_service.get_users_by_role("parent")
        
        assert len(result) == 2
        assert all(user.role == "parent" for user in result)


class TestPasswordSecurity:
    """Tests de sécurité des mots de passe."""

    def test_password_hashing(self):
        """Test de hachage des mots de passe."""
        password = "password123"
        hashed = get_password_hash(password)
        
        assert hashed != password
        assert len(hashed) > 50  # Hash bcrypt typique
        assert verify_password(password, hashed) is True

    def test_password_verification_failure(self):
        """Test d'échec de vérification de mot de passe."""
        password = "password123"
        wrong_password = "wrongpassword"
        hashed = get_password_hash(password)
        
        assert verify_password(wrong_password, hashed) is False

    def test_password_strength_validation(self):
        """Test de validation de la force du mot de passe."""
        from app.core.security import validate_password_strength
        
        # Mot de passe fort
        assert validate_password_strength("StrongP@ssw0rd123") is True
        
        # Mot de passe faible
        assert validate_password_strength("123") is False
        assert validate_password_strength("password") is False
        assert validate_password_strength("PASSWORD") is False


class TestTokenManagement:
    """Tests de gestion des tokens."""

    @patch('app.core.cache.redis_client')
    async def test_store_refresh_token(self, mock_redis):
        """Test de stockage du refresh token."""
        from app.services.token import TokenService
        
        mock_redis.set.return_value = True
        token_service = TokenService()
        
        result = await token_service.store_refresh_token(1, "refresh_token_123")
        
        assert result is True
        mock_redis.set.assert_called_once()

    @patch('app.core.cache.redis_client')
    async def test_revoke_token(self, mock_redis):
        """Test de révocation de token."""
        from app.services.token import TokenService
        
        mock_redis.delete.return_value = True
        token_service = TokenService()
        
        result = await token_service.revoke_token("token_123")
        
        assert result is True
        mock_redis.delete.assert_called_once()

    @patch('app.core.cache.redis_client')
    async def test_is_token_blacklisted(self, mock_redis):
        """Test de vérification de token blacklisté."""
        from app.services.token import TokenService
        
        mock_redis.exists.return_value = True
        token_service = TokenService()
        
        result = await token_service.is_token_blacklisted("token_123")
        
        assert result is True
        mock_redis.exists.assert_called_once()


@pytest.fixture
def mock_user():
    """Mock d'utilisateur pour les tests."""
    user = Mock(spec=User)
    user.id = 1
    user.email = "test@example.com"
    user.hashed_password = get_password_hash("password123")
    user.role = "parent"
    user.is_active = True
    user.created_at = datetime.utcnow()
    user.updated_at = datetime.utcnow()
    return user
