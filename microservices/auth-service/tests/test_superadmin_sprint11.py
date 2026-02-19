"""
Tests unitaires pour les fonctionnalités SuperAdmin Sprint 11 :
- generate_temp_password (mot de passe temporaire aléatoire)
- POST /superadmin/me/change-password (changement mot de passe)
- POST /superadmin/promotions/essai-gratuit (promotion essai gratuit)
- Rate limiting integration dans connexion_par_mot_de_passe
"""

import pytest
import string
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, date, timedelta, timezone

from app.models.ecole import (
    SuperAdminLevelEnum,
    StatutEcoleEnum,
    StatutAbonnementEnum,
    PackAbonnementEnum,
    ActionAuditEnum,
)
from app.api.superadmin import generate_temp_password


# =============================================================================
# TESTS - generate_temp_password
# =============================================================================


class TestGenerateTempPassword:
    """Tests pour la génération de mots de passe temporaires aléatoires."""

    def test_password_length_default(self):
        """Le mot de passe fait 16 caractères par défaut."""
        pwd = generate_temp_password()
        assert len(pwd) == 16

    def test_password_length_custom(self):
        """On peut demander une longueur personnalisée."""
        pwd = generate_temp_password(length=20)
        assert len(pwd) == 20

    def test_password_has_uppercase(self):
        """Le mot de passe contient au moins une majuscule."""
        for _ in range(20):
            pwd = generate_temp_password()
            assert any(c.isupper() for c in pwd), f"Pas de majuscule dans: {pwd}"

    def test_password_has_lowercase(self):
        """Le mot de passe contient au moins une minuscule."""
        for _ in range(20):
            pwd = generate_temp_password()
            assert any(c.islower() for c in pwd), f"Pas de minuscule dans: {pwd}"

    def test_password_has_digit(self):
        """Le mot de passe contient au moins un chiffre."""
        for _ in range(20):
            pwd = generate_temp_password()
            assert any(c.isdigit() for c in pwd), f"Pas de chiffre dans: {pwd}"

    def test_password_has_special_char(self):
        """Le mot de passe contient au moins un caractère spécial."""
        specials = "!@#$%&*?"
        for _ in range(20):
            pwd = generate_temp_password()
            assert any(c in specials for c in pwd), f"Pas de spécial dans: {pwd}"

    def test_password_no_fixed_prefix(self):
        """Le mot de passe ne commence PAS par le vieux préfixe Taasisi2026!."""
        for _ in range(50):
            pwd = generate_temp_password()
            assert not pwd.startswith("Taasisi2026!"), f"Ancien préfixe détecté: {pwd}"

    def test_passwords_are_unique(self):
        """Chaque appel génère un mot de passe différent."""
        passwords = {generate_temp_password() for _ in range(100)}
        assert len(passwords) == 100, "Des doublons ont été générés"

    def test_password_only_valid_chars(self):
        """Le mot de passe ne contient que des caractères valides."""
        valid_chars = set(string.ascii_letters + string.digits + "!@#$%&*?")
        for _ in range(20):
            pwd = generate_temp_password()
            for c in pwd:
                assert c in valid_chars, f"Caractère invalide '{c}' dans: {pwd}"


# =============================================================================
# TESTS - POST /superadmin/me/change-password
# =============================================================================


class TestChangePassword:
    """Tests pour le changement de mot de passe SuperAdmin."""

    @patch("app.core.security.get_password_hash", return_value="new_hash_value")
    @patch("app.core.security.verifier_mot_de_passe", return_value=True)
    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_change_password_success(
        self,
        mock_get_user,
        mock_verify,
        mock_audit,
        mock_verify_pwd,
        mock_hash,
        client,
        db_session,
        admin_headers,
    ):
        """Test de changement de mot de passe réussi."""
        mock_user = MagicMock(
            id=1,
            email="admin@taasisi.com",
            mot_de_passe_hash="old_hash",
            nom_complet="Admin Test",
        )
        mock_get_user.return_value = mock_user
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/me/change-password",
            json={
                "mot_de_passe_actuel": "OldPassword123!",
                "nouveau_mot_de_passe": "NewSecurePass2026!",
                "confirmation_mot_de_passe": "NewSecurePass2026!",
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert (
            "succès" in data["message"].lower() or "modifié" in data["message"].lower()
        )

    @patch("app.core.security.verifier_mot_de_passe", return_value=False)
    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_change_password_wrong_current(
        self,
        mock_get_user,
        mock_verify,
        mock_audit,
        mock_verify_pwd,
        client,
        db_session,
        admin_headers,
    ):
        """Test de rejet quand l'ancien mot de passe est incorrect."""
        mock_user = MagicMock(
            id=1,
            email="admin@taasisi.com",
            mot_de_passe_hash="old_hash",
        )
        mock_get_user.return_value = mock_user
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        response = client.post(
            "/superadmin/me/change-password",
            json={
                "mot_de_passe_actuel": "WrongPassword!",
                "nouveau_mot_de_passe": "NewSecurePass2026!",
                "confirmation_mot_de_passe": "NewSecurePass2026!",
            },
            headers=admin_headers,
        )

        assert response.status_code == 401
        assert "incorrect" in response.json()["detail"].lower()

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_change_password_mismatch_confirmation(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test de rejet quand la confirmation ne correspond pas."""
        mock_get_user.return_value = MagicMock(
            id=1, email="admin@taasisi.com", mot_de_passe_hash="hash"
        )
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        response = client.post(
            "/superadmin/me/change-password",
            json={
                "mot_de_passe_actuel": "OldPassword123!",
                "nouveau_mot_de_passe": "NewSecurePass2026!",
                "confirmation_mot_de_passe": "DifferentPass2026!",
            },
            headers=admin_headers,
        )

        assert response.status_code == 400
        assert "correspondent" in response.json()["detail"].lower()

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_change_password_same_as_old(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test de rejet quand le nouveau mot de passe est identique à l'ancien."""
        mock_get_user.return_value = MagicMock(
            id=1, email="admin@taasisi.com", mot_de_passe_hash="hash"
        )
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        response = client.post(
            "/superadmin/me/change-password",
            json={
                "mot_de_passe_actuel": "SamePassword2026!",
                "nouveau_mot_de_passe": "SamePassword2026!",
                "confirmation_mot_de_passe": "SamePassword2026!",
            },
            headers=admin_headers,
        )

        assert response.status_code == 400
        assert "différent" in response.json()["detail"].lower()

    def test_change_password_too_short(self, client, admin_headers):
        """Test de rejet quand le nouveau mot de passe est trop court (< 12)."""
        response = client.post(
            "/superadmin/me/change-password",
            json={
                "mot_de_passe_actuel": "OldPassword!",
                "nouveau_mot_de_passe": "Short1!",
                "confirmation_mot_de_passe": "Short1!",
            },
            headers=admin_headers,
        )

        assert response.status_code == 422  # Pydantic validation error


# =============================================================================
# TESTS - POST /superadmin/promotions/essai-gratuit
# =============================================================================


class TestPromotionEssaiGratuit:
    """Tests pour l'attribution d'essai gratuit aux écoles."""

    def _make_mock_ecole(
        self, ecole_id=1, nom="Lycée Test", statut=StatutEcoleEnum.ACTIF
    ):
        """Helper pour créer un mock d'école."""
        mock_ecole = MagicMock()
        mock_ecole.id = ecole_id
        mock_ecole.nom = nom
        mock_ecole.statut = statut
        mock_ecole.admin = MagicMock(
            email="admin@ecole.cd", numero_telephone="+243123456789"
        )
        mock_ecole.date_activation = None
        # Mock abonnements (liste vide par défaut)
        mock_ecole.abonnements = []
        return mock_ecole

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_essai_gratuit_single_school_success(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test d'attribution d'essai gratuit à une seule école."""
        mock_get_user.return_value = MagicMock(id=1, email="master@taasisi.com")
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        mock_ecole = self._make_mock_ecole()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_ecole
        db_session.execute = AsyncMock(return_value=mock_result)
        db_session.add = MagicMock()
        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1],
                "duree_jours": 30,
                "pack": "pro",
                "raison": "Promotion rentrée scolaire 2026",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["total_ecoles"] == 1
        assert data["ecoles_traitees"] == 1
        assert data["ecoles_echouees"] == 0
        assert data["duree_jours"] == 30
        assert len(data["resultats"]) == 1
        assert data["resultats"][0]["success"] is True
        assert data["resultats"][0]["ecole_nom"] == "Lycée Test"
        assert data["resultats"][0]["pack"] == "pro"

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_essai_gratuit_batch_schools(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test d'attribution d'essai gratuit en batch (plusieurs écoles)."""
        mock_get_user.return_value = MagicMock(id=1, email="master@taasisi.com")
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        ecoles = {
            1: self._make_mock_ecole(1, "Lycée A"),
            2: self._make_mock_ecole(2, "Lycée B"),
            3: self._make_mock_ecole(3, "Lycée C"),
        }

        async def mock_execute(query, *args, **kwargs):
            result = MagicMock()
            # Extract ecole_id from the query's where clause
            for eid, ecole in ecoles.items():
                result.scalar_one_or_none.return_value = ecole
                ecoles.pop(eid)
                return result
            result.scalar_one_or_none.return_value = None
            return result

        db_session.execute = AsyncMock(side_effect=mock_execute)
        db_session.add = MagicMock()
        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1, 2, 3],
                "duree_jours": 60,
                "pack": "enterprise",
                "raison": "Partenariat provincial Kinshasa",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total_ecoles"] == 3
        assert data["duree_jours"] == 60

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_essai_gratuit_school_not_found(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test quand une école n'existe pas."""
        mock_get_user.return_value = MagicMock(id=1, email="master@taasisi.com")
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db_session.execute = AsyncMock(return_value=mock_result)
        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [999],
                "duree_jours": 30,
                "pack": "pro",
                "raison": "Test école inexistante",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["ecoles_echouees"] == 1
        assert data["resultats"][0]["success"] is False
        assert "non trouvée" in data["resultats"][0]["message"]

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_essai_gratuit_deleted_school_rejected(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test que les écoles supprimées sont rejetées."""
        mock_get_user.return_value = MagicMock(id=1, email="master@taasisi.com")
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        mock_ecole = self._make_mock_ecole(statut=StatutEcoleEnum.SUPPRIME)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_ecole
        db_session.execute = AsyncMock(return_value=mock_result)
        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1],
                "duree_jours": 30,
                "pack": "pro",
                "raison": "Test école supprimée",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert data["resultats"][0]["success"] is False
        assert "supprimée" in data["resultats"][0]["message"].lower()

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_essai_gratuit_updates_existing_abonnement(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test que l'abonnement existant est mis à jour (pas de doublon)."""
        mock_get_user.return_value = MagicMock(id=1, email="master@taasisi.com")
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        mock_abo = MagicMock()
        mock_abo.pack = PackAbonnementEnum.STARTER
        mock_abo.statut = StatutAbonnementEnum.ACTIF
        mock_abo.montant_mensuel_usd = 25.0
        mock_abo.date_debut = date(2026, 1, 1)
        mock_abo.date_fin = date(2026, 3, 1)
        mock_abo.note_interne = None

        mock_ecole = self._make_mock_ecole()
        mock_ecole.abonnements = [mock_abo]

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_ecole
        db_session.execute = AsyncMock(return_value=mock_result)
        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1],
                "duree_jours": 30,
                "pack": "pro",
                "raison": "Upgrade gratuit pour fidélité",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

        # Vérifier que l'abonnement a été mis à jour
        assert mock_abo.statut == StatutAbonnementEnum.ESSAI
        assert mock_abo.montant_mensuel_usd == 0.0
        assert "PROMOTION ESSAI GRATUIT" in mock_abo.note_interne
        assert "Ancien abonnement" in mock_abo.note_interne

    @patch("app.api.superadmin.log_audit", new_callable=AsyncMock)
    @patch("app.api.superadmin.verify_superadmin_level", new_callable=AsyncMock)
    @patch("app.api.superadmin.get_current_user")
    def test_essai_gratuit_activates_pending_school(
        self, mock_get_user, mock_verify, mock_audit, client, db_session, admin_headers
    ):
        """Test que les écoles EN_ATTENTE sont automatiquement activées."""
        mock_get_user.return_value = MagicMock(id=1, email="master@taasisi.com")
        mock_verify.return_value = MagicMock(id=1, niveau=SuperAdminLevelEnum.MASTER)

        mock_ecole = self._make_mock_ecole(statut=StatutEcoleEnum.EN_ATTENTE)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_ecole
        db_session.execute = AsyncMock(return_value=mock_result)
        db_session.add = MagicMock()
        db_session.commit = AsyncMock()

        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1],
                "duree_jours": 14,
                "pack": "starter",
                "raison": "Activation nouvelle école",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 200
        assert mock_ecole.statut == StatutEcoleEnum.ACTIF

    def test_essai_gratuit_validation_duration_too_long(self, client, admin_headers):
        """Test que la durée > 365 jours est rejetée par Pydantic."""
        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1],
                "duree_jours": 500,
                "pack": "pro",
                "raison": "Durée trop longue",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 422

    def test_essai_gratuit_validation_empty_ecole_ids(self, client, admin_headers):
        """Test que la liste vide d'écoles est rejetée."""
        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [],
                "duree_jours": 30,
                "pack": "pro",
                "raison": "Liste vide test",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 422

    def test_essai_gratuit_validation_short_raison(self, client, admin_headers):
        """Test que la raison trop courte (< 5 chars) est rejetée."""
        response = client.post(
            "/superadmin/promotions/essai-gratuit",
            json={
                "ecole_ids": [1],
                "duree_jours": 30,
                "pack": "pro",
                "raison": "ab",
                "notifier_ecoles": False,
            },
            headers=admin_headers,
        )

        assert response.status_code == 422


# =============================================================================
# TESTS - Rate Limiting Integration
# =============================================================================


class TestRateLimiting:
    """Tests pour l'intégration du rate limiting dans le login."""

    def test_login_endpoint_exists_and_accepts_post(self, client):
        """Test que l'endpoint de login accepte les requêtes POST."""
        response = client.post(
            "/connexion/mot-de-passe",
            json={
                "nom_utilisateur": "testuser",
                "mot_de_passe": "wrongpassword",
            },
        )

        # Le login peut échouer (401/500) mais ne doit pas retourner 404/405
        assert response.status_code not in [404, 405]
        # Et ne doit pas retourner 429 (rate limit) au premier essai
        assert response.status_code != 429


# =============================================================================
# TESTS - Schemas Validation
# =============================================================================


class TestSchemaValidation:
    """Tests pour la validation des schémas Pydantic."""

    def test_change_password_request_valid(self):
        """Test de création d'un ChangePasswordRequest valide."""
        from app.schemas.superadmin import ChangePasswordRequest

        req = ChangePasswordRequest(
            mot_de_passe_actuel="OldPass123!",
            nouveau_mot_de_passe="NewSecurePass2026!",
            confirmation_mot_de_passe="NewSecurePass2026!",
        )
        assert req.mot_de_passe_actuel == "OldPass123!"
        assert req.nouveau_mot_de_passe == "NewSecurePass2026!"

    def test_change_password_request_new_too_short(self):
        """Test que le nouveau mot de passe < 12 caractères est rejeté."""
        from app.schemas.superadmin import ChangePasswordRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ChangePasswordRequest(
                mot_de_passe_actuel="OldPass123!",
                nouveau_mot_de_passe="Short1!",
                confirmation_mot_de_passe="Short1!",
            )

    def test_promotion_request_valid(self):
        """Test de création d'un PromotionEssaiGratuitRequest valide."""
        from app.schemas.superadmin import PromotionEssaiGratuitRequest

        req = PromotionEssaiGratuitRequest(
            ecole_ids=[1, 2, 3],
            duree_jours=30,
            pack="pro",
            raison="Promotion rentrée scolaire",
        )
        assert len(req.ecole_ids) == 3
        assert req.duree_jours == 30

    def test_promotion_request_invalid_duration(self):
        """Test que la durée > 365 est rejetée."""
        from app.schemas.superadmin import PromotionEssaiGratuitRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PromotionEssaiGratuitRequest(
                ecole_ids=[1],
                duree_jours=500,
                pack="pro",
                raison="Trop long",
            )

    def test_promotion_request_empty_ids(self):
        """Test que ecole_ids vide est rejeté."""
        from app.schemas.superadmin import PromotionEssaiGratuitRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PromotionEssaiGratuitRequest(
                ecole_ids=[],
                duree_jours=30,
                pack="pro",
                raison="Liste vide",
            )

    def test_promotion_response_fields(self):
        """Test de création d'un PromotionEssaiGratuitResponse."""
        from app.schemas.superadmin import (
            PromotionEssaiGratuitResponse,
            PromotionEcoleResultat,
        )

        result = PromotionEcoleResultat(
            ecole_id=1,
            ecole_nom="Lycée Test",
            success=True,
            message="Essai accordé",
            date_debut=date.today(),
            date_fin=date.today() + timedelta(days=30),
            pack="pro",
        )

        response = PromotionEssaiGratuitResponse(
            success=True,
            total_ecoles=1,
            ecoles_traitees=1,
            ecoles_echouees=0,
            raison="Test",
            duree_jours=30,
            resultats=[result],
            message="OK",
        )

        assert response.success is True
        assert response.total_ecoles == 1
        assert len(response.resultats) == 1


# =============================================================================
# TESTS - ActionAuditEnum
# =============================================================================


class TestAuditEnum:
    """Tests pour la nouvelle valeur d'enum d'audit."""

    def test_promotion_essai_gratuit_exists(self):
        """Test que PROMOTION_ESSAI_GRATUIT existe dans ActionAuditEnum."""
        assert hasattr(ActionAuditEnum, "PROMOTION_ESSAI_GRATUIT")
        assert (
            ActionAuditEnum.PROMOTION_ESSAI_GRATUIT.value == "PROMOTION_ESSAI_GRATUIT"
        )
