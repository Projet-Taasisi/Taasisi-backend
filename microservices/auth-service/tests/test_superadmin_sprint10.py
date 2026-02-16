"""
Tests unitaires pour les fonctionnalités SuperAdmin Sprint 10.
Couvre : Export CSV, Broadcast CRUD+Send, Config Système, Stats École.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock, PropertyMock
from fastapi import status
from datetime import datetime, timedelta, timezone

from app.models.ecole import (
    SuperAdminLevelEnum,
    StatutEcoleEnum,
    PackAbonnementEnum,
    ActionAuditEnum,
    CriticiteAuditEnum,
)
from app.api.superadmin import _get_permissions_for_level


# =============================================================================
# TESTS - Export CSV/Excel
# =============================================================================


class TestExportData:
    """Tests pour l'endpoint POST /superadmin/export."""

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_export_ecoles_csv_success(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test export CSV des écoles avec succès."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        # Mock des écoles retournées
        mock_ecole = MagicMock()
        mock_ecole.id = 1
        mock_ecole.nom = "École Test"
        mock_ecole.province = "Kinshasa"
        mock_ecole.statut = StatutEcoleEnum.ACTIF
        mock_ecole.date_creation = datetime.now(timezone.utc)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_ecole]
        db_session.execute.return_value = mock_result

        payload = {
            "data_type": "ecoles",
            "format": "csv",
        }

        response = client.post(
            "/superadmin/export", json=payload, headers=admin_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["total_lignes"] == 1
        assert data["data_type"] == "ecoles"
        assert data["format"] == "csv"
        assert "export_ecoles_" in data["filename"]
        mock_audit.assert_called()

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_export_empty_data(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test export avec données vides."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        db_session.execute.return_value = mock_result

        payload = {"data_type": "paiements", "format": "csv"}

        response = client.post(
            "/superadmin/export", json=payload, headers=admin_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["total_lignes"] == 0


# =============================================================================
# TESTS - Broadcast (Notifications globales)
# =============================================================================


class TestBroadcast:
    """Tests pour les endpoints Broadcast CRUD."""

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    async def test_list_broadcasts_empty(
        self, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test liste des broadcasts vide."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        db_session.execute.return_value = mock_result

        response = client.get("/superadmin/broadcasts", headers=admin_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["broadcasts"] == []

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_create_broadcast_success(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test création d'un broadcast avec succès."""
        mock_get_user.return_value = MagicMock(id=1, nom="Admin Master")
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        # Mock du broadcast créé (après db.add et refresh)
        mock_broadcast = MagicMock()
        mock_broadcast.id = 1
        mock_broadcast.titre = "Mise à jour importante"
        mock_broadcast.message = "Contenu du broadcast de test détaillé"
        mock_broadcast.type = "information"
        mock_broadcast.date_creation = datetime.now(timezone.utc)
        mock_broadcast.est_actif = True
        mock_broadcast.nombre_ecoles_ciblees = 0
        mock_broadcast.cree_par_id = 1

        db_session.add = MagicMock()
        db_session.commit = AsyncMock()
        db_session.refresh = AsyncMock()

        # On patch db.refresh pour retourner le mock
        async def fake_refresh(obj):
            obj.id = 1
            obj.date_creation = datetime.now(timezone.utc)

        db_session.refresh = AsyncMock(side_effect=fake_refresh)

        payload = {
            "titre": "Mise à jour importante",
            "contenu": "Contenu du broadcast de test détaillé",
            "type": "information",
        }

        response = client.post(
            "/superadmin/broadcasts", json=payload, headers=admin_headers
        )

        assert response.status_code == 201
        data = response.json()
        assert data["titre"] == "Mise à jour importante"
        assert data["envoye"] is False
        assert db_session.add.called
        db_session.commit.assert_awaited_once()
        mock_audit.assert_called()

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    async def test_get_broadcast_not_found(
        self, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test détails d'un broadcast inexistant."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db_session.execute.return_value = mock_result

        response = client.get("/superadmin/broadcasts/999", headers=admin_headers)

        assert response.status_code == 404

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_delete_broadcast_success(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test suppression d'un broadcast."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        mock_broadcast = MagicMock()
        mock_broadcast.id = 1
        mock_broadcast.titre = "À supprimer"

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_broadcast
        db_session.execute.return_value = mock_result

        db_session.delete = AsyncMock()
        db_session.commit = AsyncMock()

        response = client.delete("/superadmin/broadcasts/1", headers=admin_headers)

        assert response.status_code == 204
        db_session.delete.assert_awaited_once()
        db_session.commit.assert_awaited_once()
        mock_audit.assert_called()

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_send_broadcast_success(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test envoi d'un broadcast aux écoles actives."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        mock_broadcast = MagicMock()
        mock_broadcast.id = 1
        mock_broadcast.titre = "Broadcast test"
        mock_broadcast.est_actif = True
        mock_broadcast.ecoles_ids_cibles = None

        # 2 écoles actives
        mock_ecole1 = MagicMock(id=1, statut=StatutEcoleEnum.ACTIF)
        mock_ecole2 = MagicMock(id=2, statut=StatutEcoleEnum.ACTIF)

        db_session.execute = AsyncMock()

        # Premier appel: broadcast, deuxième: écoles
        call_count = 0

        def side_effect_execute(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            mock_result = MagicMock()
            if call_count == 1:
                # Broadcast
                mock_result.scalar_one_or_none.return_value = mock_broadcast
            else:
                # Écoles
                mock_result.scalars.return_value.all.return_value = [
                    mock_ecole1,
                    mock_ecole2,
                ]
            return mock_result

        db_session.execute = AsyncMock(side_effect=side_effect_execute)
        db_session.commit = AsyncMock()

        response = client.post("/superadmin/broadcasts/1/send", headers=admin_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["ecoles_notifiees"] == 2
        assert data["broadcast_id"] == 1
        mock_audit.assert_called()

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    async def test_send_broadcast_already_sent(
        self, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test envoi d'un broadcast déjà envoyé."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        mock_broadcast = MagicMock()
        mock_broadcast.id = 1
        mock_broadcast.est_actif = False  # Déjà envoyé

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_broadcast
        db_session.execute.return_value = mock_result

        response = client.post("/superadmin/broadcasts/1/send", headers=admin_headers)

        assert response.status_code == 400


# =============================================================================
# TESTS - Configurations globales système
# =============================================================================


class TestSystemConfig:
    """Tests pour les endpoints de configuration système."""

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    async def test_list_system_config(
        self, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test liste des configurations système."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        mock_config = MagicMock()
        mock_config.cle = "maintenance_active"
        mock_config.valeur = "false"
        mock_config.description = "Mode maintenance"
        mock_config.modifie_le = datetime.now(timezone.utc)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_config]
        db_session.execute.return_value = mock_result

        response = client.get("/superadmin/system/config", headers=admin_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["configs"][0]["cle"] == "maintenance_active"
        assert data["configs"][0]["valeur"] == "false"

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_update_system_config_create_new(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test création d'une nouvelle configuration système."""
        mock_get_user.return_value = MagicMock(id=1, nom="Admin")
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        # Config n'existe pas encore
        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db_session.execute.return_value = mock_result

        db_session.add = MagicMock()
        db_session.commit = AsyncMock()

        # Mock refresh
        mock_config = MagicMock()
        mock_config.cle = "rappel_auto_jours"
        mock_config.valeur = "7"
        mock_config.description = "Jours avant rappel auto"
        mock_config.modifie_le = datetime.now(timezone.utc)

        db_session.refresh = AsyncMock(
            side_effect=lambda obj: setattr(obj, "cle", "rappel_auto_jours")
            or setattr(obj, "valeur", "7")
            or setattr(obj, "description", "Jours avant rappel auto")
            or setattr(obj, "modifie_le", datetime.now(timezone.utc))
        )

        payload = {
            "valeur": "7",
            "description": "Jours avant rappel auto",
        }

        response = client.put(
            "/superadmin/system/config/rappel_auto_jours",
            json=payload,
            headers=admin_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["cle"] == "rappel_auto_jours"
        assert data["valeur"] == "7"
        assert db_session.add.called
        db_session.commit.assert_awaited_once()
        mock_audit.assert_called()

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_update_system_config_existing(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test mise à jour d'une configuration existante."""
        mock_get_user.return_value = MagicMock(id=1, nom="Admin")
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        # Config existe déjà
        mock_config = MagicMock()
        mock_config.cle = "max_ecoles"
        mock_config.valeur = "50"
        mock_config.description = "Nombre max d'écoles"
        mock_config.modifie_le = datetime.now(timezone.utc)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_config
        db_session.execute.return_value = mock_result

        db_session.commit = AsyncMock()
        db_session.refresh = AsyncMock()

        payload = {"valeur": "100"}

        response = client.put(
            "/superadmin/system/config/max_ecoles",
            json=payload,
            headers=admin_headers,
        )

        assert response.status_code == 200
        assert mock_config.valeur == "100"
        db_session.commit.assert_awaited_once()
        mock_audit.assert_called()


# =============================================================================
# TESTS - Statistiques d'utilisation par école
# =============================================================================


class TestEcoleStats:
    """Tests pour l'endpoint GET /superadmin/ecoles/{id}/stats."""

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    @patch("app.api.superadmin.log_audit")
    async def test_get_ecole_stats_success(
        self, mock_audit, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test récupération des statistiques d'une école."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        now = datetime.now(timezone.utc)

        # Mock école
        mock_ecole = MagicMock()
        mock_ecole.id = 1
        mock_ecole.nom = "École Brillante"
        mock_ecole.province = "Kinshasa"

        # Mock abonnement
        mock_abonnement = MagicMock()
        mock_abonnement.pack = PackAbonnementEnum.PRO
        mock_abonnement.statut = MagicMock(value="actif")
        mock_abonnement.date_debut = now - timedelta(days=180)
        mock_abonnement.date_fin = now + timedelta(days=185)

        # Séquence d'appels execute():
        # 1. École, 2. Abonnement, 3. sum(paiements), 4. dernier paiement
        # 5. count(utilisateurs), 6. count(audit_actions)
        call_count = 0

        def side_effect_execute(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            mock_result = MagicMock()
            if call_count == 1:
                mock_result.scalar_one_or_none.return_value = mock_ecole
            elif call_count == 2:
                mock_result.scalar_one_or_none.return_value = mock_abonnement
            elif call_count == 3:
                mock_result.scalar.return_value = 450.0
            elif call_count == 4:
                mock_result.scalar_one_or_none.return_value = now - timedelta(days=5)
            elif call_count == 5:
                mock_result.scalar.return_value = 15
            elif call_count == 6:
                mock_result.scalar.return_value = 42
            return mock_result

        db_session.execute = AsyncMock(side_effect=side_effect_execute)

        response = client.get("/superadmin/ecoles/1/stats", headers=admin_headers)

        assert response.status_code == 200
        data = response.json()
        assert data["ecole_id"] == 1
        assert data["nom"] == "École Brillante"
        assert data["province"] == "Kinshasa"
        assert data["nombre_utilisateurs"] == 15
        assert data["actions_30_jours"] == 42
        assert data["paiements_total"] == 450.0
        assert data["jours_restants"] >= 180
        assert data["pack"] == "pro"
        mock_audit.assert_called()

    @patch("app.api.superadmin.get_current_user")
    @patch("app.api.superadmin.verify_superadmin_level")
    async def test_get_ecole_stats_not_found(
        self, mock_verify, mock_get_user, client, db_session, admin_headers
    ):
        """Test statistiques d'une école inexistante."""
        mock_get_user.return_value = MagicMock(id=1)
        mock_verify.return_value = MagicMock(niveau=SuperAdminLevelEnum.MASTER)

        db_session.execute = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db_session.execute.return_value = mock_result

        response = client.get("/superadmin/ecoles/999/stats", headers=admin_headers)

        assert response.status_code == 404
