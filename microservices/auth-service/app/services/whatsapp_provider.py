"""
Provider WhatsApp Business API pour Taasisi.

Ce module intègre le service de notifications avec WhatsApp Business API
pour permettre l'envoi de messages aux administrateurs d'écoles.

WhatsApp est très populaire en RDC et offre :
- Taux de lecture très élevé (>95%)
- Possibilité d'envoyer des médias (images, PDF)
- Support multilingue
- Notifications riches avec boutons

Documentation officielle :
https://developers.facebook.com/docs/whatsapp/cloud-api/

Configuration requise :
- WHATSAPP_PHONE_NUMBER_ID : ID du numéro WhatsApp Business
- WHATSAPP_ACCESS_TOKEN : Token d'accès permanent
- WHATSAPP_BUSINESS_ACCOUNT_ID : ID du compte Business (optionnel)

Templates approuvés requis :
- taasisi_welcome : Message de bienvenue avec password
- taasisi_password_reset : Réinitialisation de mot de passe
- taasisi_suspension : Notification de suspension
- taasisi_broadcast : Annonces générales
"""

import os
import logging
import httpx
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS ET DATACLASSES
# =============================================================================


class WhatsAppMessageType(str, Enum):
    """Types de messages WhatsApp."""

    TEXT = "text"
    TEMPLATE = "template"
    IMAGE = "image"
    DOCUMENT = "document"
    INTERACTIVE = "interactive"


@dataclass
class WhatsAppResult:
    """Résultat d'un envoi WhatsApp."""

    success: bool
    message_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None


@dataclass
class WhatsAppTemplate:
    """Définition d'un template WhatsApp approuvé."""

    name: str
    language: str = "fr"  # Français par défaut
    components: List[Dict[str, Any]] = None


# =============================================================================
# PROVIDER WHATSAPP BUSINESS
# =============================================================================


class WhatsAppBusinessProvider:
    """
    Provider WhatsApp Business API (Cloud API).

    Utilise l'API Cloud de Meta (Facebook) pour WhatsApp Business.
    Cette API est recommandée pour les nouvelles intégrations car elle ne
    nécessite pas d'hébergement de serveur.

    Prérequis :
    1. Créer une App Facebook pour WhatsApp Business
    2. Configurer un numéro de téléphone dédié
    3. Faire approuver les templates de messages
    4. Obtenir un token d'accès permanent

    Limitations :
    - Les messages vers des utilisateurs qui n'ont pas initié de conversation
      doivent utiliser des templates approuvés
    - Fenêtre de 24h pour les messages libres après une interaction

    Templates Taasisi à faire approuver :
    - taasisi_welcome : "Bienvenue sur Taasisi! Votre école {{1}} a été créée.
                         Votre mot de passe: {{2}}"
    - taasisi_password_reset : "Taasisi - Nouveau mot de passe: {{1}}"
    - taasisi_suspension : "Votre accès Taasisi a été suspendu. Raison: {{1}}"
    """

    def __init__(
        self, phone_number_id: Optional[str] = None, access_token: Optional[str] = None
    ):
        """
        Initialise le provider WhatsApp Business.

        Args:
            phone_number_id: ID du numéro WhatsApp Business
            access_token: Token d'accès Meta
        """
        self.phone_number_id = phone_number_id or os.getenv(
            "WHATSAPP_PHONE_NUMBER_ID", ""
        )
        self.access_token = access_token or os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        self.business_account_id = os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
        self.base_url = "https://graph.facebook.com/v18.0"
        self.timeout = 30

        # Templates pré-définis pour Taasisi
        self.templates = {
            "welcome": WhatsAppTemplate(
                name="taasisi_welcome",
                language="fr",
                components=[
                    {"type": "body", "parameters": []}  # Sera rempli dynamiquement
                ],
            ),
            "password_reset": WhatsAppTemplate(
                name="taasisi_password_reset", language="fr"
            ),
            "suspension": WhatsAppTemplate(name="taasisi_suspension", language="fr"),
            "broadcast": WhatsAppTemplate(name="taasisi_broadcast", language="fr"),
        }

    def _format_phone_number(self, phone: str) -> str:
        """
        Formate un numéro de téléphone pour WhatsApp.

        WhatsApp attend le format : code_pays + numéro (sans +)
        Exemple : +243812345678 -> 243812345678
        """
        # Enlever le + et les espaces
        formatted = phone.replace("+", "").replace(" ", "").replace("-", "")
        return formatted

    async def send_text_message(
        self, phone_number: str, message: str
    ) -> WhatsAppResult:
        """
        Envoie un message texte simple via WhatsApp.

        Note : Ce type de message ne fonctionne que dans la fenêtre de 24h
        après une interaction initiée par l'utilisateur.

        Args:
            phone_number: Numéro au format +243XXXXXXXXX
            message: Texte du message

        Returns:
            WhatsAppResult
        """
        if not self.phone_number_id or not self.access_token:
            return WhatsAppResult(
                success=False,
                error_message="WhatsApp Business API non configurée. Vérifiez WHATSAPP_PHONE_NUMBER_ID et WHATSAPP_ACCESS_TOKEN.",
            )

        formatted_phone = self._format_phone_number(phone_number)

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": formatted_phone,
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }

        return await self._send_message(payload)

    async def send_template_message(
        self,
        phone_number: str,
        template_name: str,
        parameters: List[str],
        language: str = "fr",
    ) -> WhatsAppResult:
        """
        Envoie un message basé sur un template approuvé.

        Les templates doivent être approuvés par Meta avant utilisation.
        C'est la seule façon d'envoyer des messages proactifs (hors fenêtre 24h).

        Args:
            phone_number: Numéro destinataire
            template_name: Nom du template approuvé
            parameters: Liste des paramètres à insérer dans le template
            language: Code langue (fr, en, sw, ln, etc.)

        Returns:
            WhatsAppResult
        """
        if not self.phone_number_id or not self.access_token:
            return WhatsAppResult(
                success=False, error_message="WhatsApp Business API non configurée."
            )

        formatted_phone = self._format_phone_number(phone_number)

        # Construire les composants du template
        components = []
        if parameters:
            body_params = [{"type": "text", "text": param} for param in parameters]
            components.append({"type": "body", "parameters": body_params})

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": formatted_phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language},
                "components": components,
            },
        }

        return await self._send_message(payload)

    async def _send_message(self, payload: Dict[str, Any]) -> WhatsAppResult:
        """
        Envoie un message via l'API WhatsApp.

        Args:
            payload: Corps de la requête

        Returns:
            WhatsAppResult
        """
        url = f"{self.base_url}/{self.phone_number_id}/messages"

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    timeout=self.timeout,
                )

                data = response.json()

                if response.status_code == 200:
                    # Succès
                    messages = data.get("messages", [])
                    message_id = messages[0].get("id", "") if messages else ""

                    logger.info(f"WhatsApp message sent: {message_id}")

                    return WhatsAppResult(
                        success=True, message_id=message_id, sent_at=datetime.now()
                    )
                else:
                    # Erreur
                    error = data.get("error", {})
                    error_code = error.get("code", "unknown")
                    error_message = error.get("message", "Unknown error")

                    logger.error(f"WhatsApp error: {error_code} - {error_message}")

                    return WhatsAppResult(
                        success=False,
                        error_code=str(error_code),
                        error_message=error_message,
                    )

        except httpx.TimeoutException:
            logger.error("WhatsApp API timeout")
            return WhatsAppResult(
                success=False, error_message="Timeout lors de la connexion à WhatsApp"
            )
        except Exception as e:
            logger.error(f"WhatsApp error: {str(e)}")
            return WhatsAppResult(success=False, error_message=str(e))

    # -------------------------------------------------------------------------
    # Méthodes spécifiques Taasisi
    # -------------------------------------------------------------------------

    async def send_welcome_message(
        self, phone_number: str, school_name: str, temp_password: str
    ) -> WhatsAppResult:
        """
        Envoie le message de bienvenue à un nouvel admin.

        Utilise le template 'taasisi_welcome' approuvé.
        """
        return await self.send_template_message(
            phone_number=phone_number,
            template_name="taasisi_welcome",
            parameters=[school_name, temp_password],
        )

    async def send_password_reset_message(
        self, phone_number: str, new_password: str
    ) -> WhatsAppResult:
        """
        Envoie un nouveau mot de passe via WhatsApp.
        """
        return await self.send_template_message(
            phone_number=phone_number,
            template_name="taasisi_password_reset",
            parameters=[new_password],
        )

    async def send_suspension_message(
        self, phone_number: str, school_name: str, reason: str
    ) -> WhatsAppResult:
        """
        Notifie une suspension de compte via WhatsApp.
        """
        return await self.send_template_message(
            phone_number=phone_number,
            template_name="taasisi_suspension",
            parameters=[school_name, reason],
        )

    async def send_broadcast_message(
        self, phone_numbers: List[str], title: str, message: str
    ) -> Dict[str, WhatsAppResult]:
        """
        Envoie un broadcast à plusieurs destinataires.

        Note : Chaque message est envoyé individuellement.
        Pour de gros volumes, considérer un batch processing.

        Args:
            phone_numbers: Liste des numéros
            title: Titre du message
            message: Corps du message

        Returns:
            Dict avec le résultat pour chaque numéro
        """
        results = {}

        for phone in phone_numbers:
            result = await self.send_template_message(
                phone_number=phone,
                template_name="taasisi_broadcast",
                parameters=[title, message],
            )
            results[phone] = result

        return results

    async def check_phone_registration(self, phone_number: str) -> bool:
        """
        Vérifie si un numéro est enregistré sur WhatsApp.

        Note : Cette vérification consomme des crédits API.
        À utiliser avec modération.
        """
        formatted_phone = self._format_phone_number(phone_number)
        url = f"{self.base_url}/{self.phone_number_id}/contacts"

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    json={
                        "blocking": "wait",
                        "contacts": [f"+{formatted_phone}"],
                        "force_check": True,
                    },
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    timeout=self.timeout,
                )

                if response.status_code == 200:
                    data = response.json()
                    contacts = data.get("contacts", [])
                    if contacts:
                        return contacts[0].get("status") == "valid"
        except Exception as e:
            logger.error(f"WhatsApp contact check error: {str(e)}")

        return False


# =============================================================================
# MOCK PROVIDER POUR DÉVELOPPEMENT
# =============================================================================


class MockWhatsAppProvider(WhatsAppBusinessProvider):
    """
    Provider WhatsApp factice pour le développement.

    Simule les envois de messages sans appeler l'API réelle.
    Utile pour les tests et le développement local.
    """

    def __init__(self):
        super().__init__(phone_number_id="MOCK", access_token="MOCK")
        self.sent_messages: List[Dict[str, Any]] = []

    async def _send_message(self, payload: Dict[str, Any]) -> WhatsAppResult:
        """Simule l'envoi d'un message."""

        message_id = f"MOCK-WA-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        # Stocker le message
        self.sent_messages.append(
            {"payload": payload, "message_id": message_id, "sent_at": datetime.now()}
        )

        logger.info(f"[MOCK WhatsApp] Message sent: {message_id}")
        logger.debug(f"[MOCK WhatsApp] Payload: {payload}")

        return WhatsAppResult(
            success=True, message_id=message_id, sent_at=datetime.now()
        )

    async def check_phone_registration(self, phone_number: str) -> bool:
        """Simule toujours un numéro valide."""
        return True


# =============================================================================
# INSTANCE GLOBALE
# =============================================================================


def get_whatsapp_provider() -> WhatsAppBusinessProvider:
    """
    Retourne le provider WhatsApp approprié selon l'environnement.

    En développement (sans credentials), retourne le MockProvider.
    En production (avec credentials), retourne le vrai provider.
    """
    if os.getenv("WHATSAPP_PHONE_NUMBER_ID") and os.getenv("WHATSAPP_ACCESS_TOKEN"):
        return WhatsAppBusinessProvider()
    else:
        logger.warning("WhatsApp credentials not configured, using MockProvider")
        return MockWhatsAppProvider()


# Instance par défaut
whatsapp_provider = get_whatsapp_provider()
