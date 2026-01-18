"""
Providers SMS réels pour les opérateurs de la RDC.

Ce module contient les implémentations concrètes des providers SMS
pour les principaux opérateurs télécom de la République Démocratique du Congo :

1. Orange RDC (Orange Money) - Premier opérateur du pays
2. Airtel RDC (Airtel Money) - Deuxième opérateur
3. Vodacom RDC (M-Pesa) - Très populaire à l'Est (Goma, Bukavu, Lubumbashi)

Chaque provider implémente l'interface SMSProvider et peut être facilement
échangé selon les besoins de l'entreprise ou la couverture géographique.

Configuration requise dans les variables d'environnement :
- ORANGE_SMS_API_KEY : Clé API Orange
- ORANGE_SMS_API_SECRET : Secret Orange
- AIRTEL_SMS_API_KEY : Clé API Airtel
- AIRTEL_SMS_SENDER_ID : ID d'expéditeur Airtel
- MPESA_SMS_API_KEY : Clé API M-Pesa/Vodacom
- MPESA_SMS_SHORT_CODE : Code court M-Pesa
"""

import os
import logging
import httpx
from abc import ABC
from typing import Optional, Dict, Any
from datetime import datetime
from dataclasses import dataclass

from .notifications import (
    SMSProvider,
    NotificationResult,
    NotificationChannel,
    NotificationStatus,
)

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION CENTRALISÉE
# =============================================================================


@dataclass
class SMSProviderConfig:
    """Configuration pour un provider SMS."""

    api_key: str
    api_secret: Optional[str] = None
    sender_id: str = "TAASISI"
    base_url: str = ""
    timeout: int = 30  # seconds


# =============================================================================
# PROVIDER - Orange RDC
# =============================================================================


class OrangeSMSProvider(SMSProvider):
    """
    Provider SMS pour Orange RDC.

    Utilise l'API SMS d'Orange via le portail Orange Partner.
    Documentation : https://developer.orange.com/apis/sms-cd/

    Configuration requise :
    - ORANGE_SMS_API_KEY : Client ID de l'application
    - ORANGE_SMS_API_SECRET : Client Secret
    - ORANGE_SMS_SENDER_ID : Numéro/nom d'expéditeur (optionnel)

    Workflow d'authentification :
    1. Obtenir un token OAuth2 avec client_credentials
    2. Utiliser le token pour envoyer les SMS

    Tarification estimée (2026) :
    - ~0.05 USD par SMS sortant (national)
    - Packs disponibles pour réduction volume
    """

    def __init__(self, config: Optional[SMSProviderConfig] = None):
        """
        Initialise le provider Orange SMS.

        Args:
            config: Configuration (ou lue depuis les variables d'environnement)
        """
        self.config = config or SMSProviderConfig(
            api_key=os.getenv("ORANGE_SMS_API_KEY", ""),
            api_secret=os.getenv("ORANGE_SMS_API_SECRET", ""),
            sender_id=os.getenv("ORANGE_SMS_SENDER_ID", "TAASISI"),
            base_url="https://api.orange.com/smsmessaging/v1",
        )
        self._access_token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None

    async def _get_access_token(self) -> str:
        """
        Obtient un token OAuth2 pour l'API Orange.

        Le token est mis en cache jusqu'à expiration.
        """
        # Vérifier si le token est encore valide
        if (
            self._access_token
            and self._token_expiry
            and datetime.now() < self._token_expiry
        ):
            return self._access_token

        # Obtenir un nouveau token
        auth_url = "https://api.orange.com/oauth/v3/token"

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    auth_url,
                    data={"grant_type": "client_credentials"},
                    auth=(self.config.api_key, self.config.api_secret),
                    timeout=self.config.timeout,
                )

                if response.status_code == 200:
                    data = response.json()
                    self._access_token = data.get("access_token")
                    # Token valide pendant 1 heure généralement
                    expires_in = data.get("expires_in", 3600)
                    from datetime import timedelta

                    self._token_expiry = datetime.now() + timedelta(
                        seconds=expires_in - 60
                    )
                    return self._access_token
                else:
                    logger.error(
                        f"Orange OAuth failed: {response.status_code} - {response.text}"
                    )
                    raise Exception(
                        f"Orange authentication failed: {response.status_code}"
                    )

            except Exception as e:
                logger.error(f"Orange OAuth error: {str(e)}")
                raise

    async def send_sms(
        self, phone_number: str, message: str, sender_id: Optional[str] = None
    ) -> NotificationResult:
        """
        Envoie un SMS via l'API Orange RDC.

        Args:
            phone_number: Numéro au format +243XXXXXXXXX
            message: Contenu du SMS (max 160 chars pour 1 crédit)
            sender_id: ID d'expéditeur (optionnel)

        Returns:
            NotificationResult avec statut d'envoi
        """
        # Vérifier la configuration
        if not self.config.api_key or not self.config.api_secret:
            logger.error("Orange SMS: API credentials not configured")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Orange SMS API non configurée. Vérifiez ORANGE_SMS_API_KEY et ORANGE_SMS_API_SECRET.",
            )

        # Valider le numéro
        if not phone_number.startswith("+243"):
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Numéro invalide. Format requis: +243XXXXXXXXX",
            )

        try:
            # Obtenir le token
            token = await self._get_access_token()

            # Formater le numéro pour Orange (sans le +)
            formatted_number = phone_number.replace("+", "")

            # Construire la requête
            sms_url = (
                f"{self.config.base_url}/outbound/tel%3A%2B{formatted_number}/requests"
            )

            payload = {
                "outboundSMSMessageRequest": {
                    "address": f"tel:{phone_number}",
                    "senderAddress": f"tel:{sender_id or self.config.sender_id}",
                    "outboundSMSTextMessage": {"message": message},
                }
            }

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    sms_url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                    timeout=self.config.timeout,
                )

                if response.status_code in [200, 201]:
                    data = response.json()
                    message_id = data.get("outboundSMSMessageRequest", {}).get(
                        "resourceURL", ""
                    )

                    logger.info(f"Orange SMS sent to {phone_number}: {message_id}")

                    return NotificationResult(
                        channel=NotificationChannel.SMS,
                        status=NotificationStatus.SENT,
                        message_id=message_id,
                        sent_at=datetime.now(),
                    )
                else:
                    error_msg = response.text
                    logger.error(
                        f"Orange SMS failed: {response.status_code} - {error_msg}"
                    )

                    return NotificationResult(
                        channel=NotificationChannel.SMS,
                        status=NotificationStatus.FAILED,
                        error_message=f"Orange API error: {response.status_code}",
                    )

        except httpx.TimeoutException:
            logger.error(f"Orange SMS timeout for {phone_number}")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Timeout lors de la connexion à Orange",
            )
        except Exception as e:
            logger.error(f"Orange SMS error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )

    async def check_balance(self) -> float:
        """
        Vérifie le solde SMS disponible sur le compte Orange.

        Note: L'API Orange ne fournit pas directement cette information.
        Il faut consulter le portail Orange Partner.
        """
        logger.warning("Orange SMS balance check not implemented - check portal")
        return -1.0  # Indique que la vérification n'est pas disponible


# =============================================================================
# PROVIDER - Airtel RDC
# =============================================================================


class AirtelSMSProvider(SMSProvider):
    """
    Provider SMS pour Airtel RDC.

    Utilise l'API SMS d'Airtel Africa.
    Documentation : https://developers.airtel.africa/

    Configuration requise :
    - AIRTEL_SMS_API_KEY : Clé API
    - AIRTEL_SMS_SENDER_ID : ID d'expéditeur enregistré

    Particularités Airtel RDC :
    - Bon réseau dans les grandes villes
    - Tarifs compétitifs pour les entreprises
    - Support du sender ID personnalisé
    """

    def __init__(self, config: Optional[SMSProviderConfig] = None):
        self.config = config or SMSProviderConfig(
            api_key=os.getenv("AIRTEL_SMS_API_KEY", ""),
            sender_id=os.getenv("AIRTEL_SMS_SENDER_ID", "TAASISI"),
            base_url="https://openapi.airtel.africa/standard/v1",
        )

    async def send_sms(
        self, phone_number: str, message: str, sender_id: Optional[str] = None
    ) -> NotificationResult:
        """
        Envoie un SMS via l'API Airtel RDC.
        """
        if not self.config.api_key:
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Airtel SMS API non configurée. Vérifiez AIRTEL_SMS_API_KEY.",
            )

        if not phone_number.startswith("+243"):
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Numéro invalide. Format requis: +243XXXXXXXXX",
            )

        try:
            # Airtel utilise le format sans + et avec code pays
            msisdn = phone_number.replace("+", "")

            payload = {
                "recipient": {"msisdn": msisdn},
                "message": message,
                "sender_id": sender_id or self.config.sender_id,
            }

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.config.base_url}/sms/v2/send",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.config.api_key}",
                        "Content-Type": "application/json",
                        "X-Country": "CD",  # Code pays RDC
                    },
                    timeout=self.config.timeout,
                )

                if response.status_code in [200, 201]:
                    data = response.json()

                    if data.get("status", {}).get("success"):
                        message_id = data.get("data", {}).get("transaction_id", "")

                        logger.info(f"Airtel SMS sent to {phone_number}: {message_id}")

                        return NotificationResult(
                            channel=NotificationChannel.SMS,
                            status=NotificationStatus.SENT,
                            message_id=message_id,
                            sent_at=datetime.now(),
                        )

                error_msg = (
                    response.json().get("status", {}).get("message", "Unknown error")
                )
                logger.error(f"Airtel SMS failed: {error_msg}")

                return NotificationResult(
                    channel=NotificationChannel.SMS,
                    status=NotificationStatus.FAILED,
                    error_message=f"Airtel API: {error_msg}",
                )

        except httpx.TimeoutException:
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Timeout Airtel",
            )
        except Exception as e:
            logger.error(f"Airtel SMS error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )

    async def check_balance(self) -> float:
        """Vérifie le solde SMS Airtel."""
        logger.warning("Airtel SMS balance check not implemented")
        return -1.0


# =============================================================================
# PROVIDER - M-Pesa (Vodacom RDC)
# =============================================================================


class MPesaSMSProvider(SMSProvider):
    """
    Provider SMS pour M-Pesa / Vodacom RDC.

    Utilise l'API Vodacom/Safaricom M-Pesa.
    Documentation : https://developer.safaricom.co.ke/

    Configuration requise :
    - MPESA_SMS_API_KEY : Clé API M-Pesa
    - MPESA_SMS_SHORT_CODE : Code court enregistré
    - MPESA_SMS_PASSKEY : Passkey pour l'authentification

    Particularités M-Pesa RDC :
    - Très populaire à l'Est (Goma, Bukavu, Lubumbashi)
    - Intégration étroite avec les paiements
    - Bon réseau dans les zones minières

    Note : L'API M-Pesa est principalement conçue pour les paiements.
    Pour les SMS, on utilise souvent une passerelle tierce ou l'API Vodacom standard.
    """

    def __init__(self, config: Optional[SMSProviderConfig] = None):
        self.config = config or SMSProviderConfig(
            api_key=os.getenv("MPESA_SMS_API_KEY", ""),
            api_secret=os.getenv("MPESA_SMS_PASSKEY", ""),
            sender_id=os.getenv("MPESA_SMS_SHORT_CODE", "TAASISI"),
            base_url="https://api.vodacom.co.cd/v1",  # URL fictive - à adapter
        )

    async def send_sms(
        self, phone_number: str, message: str, sender_id: Optional[str] = None
    ) -> NotificationResult:
        """
        Envoie un SMS via M-Pesa/Vodacom RDC.

        Note : L'implémentation exacte dépend de l'API disponible en RDC.
        Cette version est une structure de base à adapter après
        obtention des credentials officiels.
        """
        if not self.config.api_key:
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="M-Pesa SMS API non configurée. Vérifiez MPESA_SMS_API_KEY.",
            )

        if not phone_number.startswith("+243"):
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Numéro invalide. Format requis: +243XXXXXXXXX",
            )

        try:
            # Format M-Pesa : 243XXXXXXXXX (sans +)
            msisdn = phone_number.replace("+", "")

            payload = {
                "phone": msisdn,
                "message": message,
                "sender": sender_id or self.config.sender_id,
            }

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.config.base_url}/sms/send",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.config.api_key}",
                        "Content-Type": "application/json",
                    },
                    timeout=self.config.timeout,
                )

                if response.status_code in [200, 201]:
                    data = response.json()
                    message_id = data.get("message_id", data.get("reference", ""))

                    logger.info(f"M-Pesa SMS sent to {phone_number}: {message_id}")

                    return NotificationResult(
                        channel=NotificationChannel.SMS,
                        status=NotificationStatus.SENT,
                        message_id=message_id,
                        sent_at=datetime.now(),
                    )

                logger.error(f"M-Pesa SMS failed: {response.status_code}")
                return NotificationResult(
                    channel=NotificationChannel.SMS,
                    status=NotificationStatus.FAILED,
                    error_message=f"M-Pesa API error: {response.status_code}",
                )

        except Exception as e:
            logger.error(f"M-Pesa SMS error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )

    async def check_balance(self) -> float:
        """Vérifie le solde SMS M-Pesa."""
        logger.warning("M-Pesa SMS balance check not implemented")
        return -1.0


# =============================================================================
# PROVIDER - Twilio (Backup International)
# =============================================================================


class TwilioSMSProvider(SMSProvider):
    """
    Provider SMS Twilio comme backup international.

    Utilisation recommandée :
    - Fallback si les opérateurs locaux sont indisponibles
    - Envoi vers des numéros hors RDC
    - Tests en développement

    Configuration :
    - TWILIO_ACCOUNT_SID : SID du compte
    - TWILIO_AUTH_TOKEN : Token d'authentification
    - TWILIO_PHONE_NUMBER : Numéro d'envoi (+1XXXXXXXXXX)

    Tarification (2026) :
    - ~0.08 USD par SMS vers la RDC
    - Plus cher que les opérateurs locaux mais plus fiable
    """

    def __init__(self, config: Optional[SMSProviderConfig] = None):
        self.config = config or SMSProviderConfig(
            api_key=os.getenv("TWILIO_ACCOUNT_SID", ""),
            api_secret=os.getenv("TWILIO_AUTH_TOKEN", ""),
            sender_id=os.getenv("TWILIO_PHONE_NUMBER", ""),
            base_url="https://api.twilio.com/2010-04-01",
        )

    async def send_sms(
        self, phone_number: str, message: str, sender_id: Optional[str] = None
    ) -> NotificationResult:
        """Envoie un SMS via Twilio."""

        if not self.config.api_key or not self.config.api_secret:
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Twilio non configuré. Vérifiez TWILIO_ACCOUNT_SID et TWILIO_AUTH_TOKEN.",
            )

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.config.base_url}/Accounts/{self.config.api_key}/Messages.json",
                    data={
                        "To": phone_number,
                        "From": sender_id or self.config.sender_id,
                        "Body": message,
                    },
                    auth=(self.config.api_key, self.config.api_secret),
                    timeout=self.config.timeout,
                )

                if response.status_code == 201:
                    data = response.json()
                    message_id = data.get("sid", "")

                    logger.info(f"Twilio SMS sent to {phone_number}: {message_id}")

                    return NotificationResult(
                        channel=NotificationChannel.SMS,
                        status=NotificationStatus.SENT,
                        message_id=message_id,
                        sent_at=datetime.now(),
                    )

                error_msg = response.json().get("message", "Unknown error")
                logger.error(f"Twilio SMS failed: {error_msg}")

                return NotificationResult(
                    channel=NotificationChannel.SMS,
                    status=NotificationStatus.FAILED,
                    error_message=f"Twilio: {error_msg}",
                )

        except Exception as e:
            logger.error(f"Twilio SMS error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )

    async def check_balance(self) -> float:
        """Vérifie le solde Twilio."""
        # Twilio permet de vérifier le solde via l'API
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.config.base_url}/Accounts/{self.config.api_key}/Balance.json",
                    auth=(self.config.api_key, self.config.api_secret),
                    timeout=self.config.timeout,
                )

                if response.status_code == 200:
                    data = response.json()
                    return float(data.get("balance", 0))
        except Exception as e:
            logger.error(f"Twilio balance check error: {str(e)}")

        return -1.0


# =============================================================================
# SÉLECTEUR INTELLIGENT DE PROVIDER
# =============================================================================


class SmartSMSRouter:
    """
    Sélectionne automatiquement le meilleur provider SMS selon le numéro.

    Logique de sélection :
    - Détecte l'opérateur à partir du préfixe du numéro
    - Utilise le provider correspondant
    - Fallback vers Twilio si le provider local échoue

    Préfixes RDC (+243) :
    - 81, 82, 83, 84, 85 : Orange
    - 97, 98, 99 : Airtel
    - 81, 82 (certains), 90, 91 : Vodacom (M-Pesa)

    Note : Les préfixes peuvent changer. Vérifiez régulièrement.
    """

    # Mapping des préfixes vers les opérateurs
    PREFIX_MAPPING = {
        # Orange RDC
        "81": "orange",
        "82": "orange",
        "83": "orange",
        "84": "orange",
        "85": "orange",
        "89": "orange",
        # Airtel RDC
        "97": "airtel",
        "98": "airtel",
        "99": "airtel",
        # Vodacom (M-Pesa) RDC
        "80": "mpesa",
        "90": "mpesa",
        "91": "mpesa",
    }

    def __init__(
        self,
        orange_provider: Optional[OrangeSMSProvider] = None,
        airtel_provider: Optional[AirtelSMSProvider] = None,
        mpesa_provider: Optional[MPesaSMSProvider] = None,
        twilio_provider: Optional[TwilioSMSProvider] = None,
    ):
        """
        Initialise le routeur avec les providers disponibles.

        Les providers sont optionnels et seront créés par défaut
        s'ils ne sont pas fournis.
        """
        self.providers = {
            "orange": orange_provider or OrangeSMSProvider(),
            "airtel": airtel_provider or AirtelSMSProvider(),
            "mpesa": mpesa_provider or MPesaSMSProvider(),
            "twilio": twilio_provider or TwilioSMSProvider(),
        }
        self.default_provider = "twilio"  # Fallback

    def detect_operator(self, phone_number: str) -> str:
        """
        Détecte l'opérateur à partir du numéro de téléphone.

        Args:
            phone_number: Numéro au format +243XXXXXXXXX

        Returns:
            Nom du provider (orange, airtel, mpesa, twilio)
        """
        if not phone_number.startswith("+243") or len(phone_number) < 6:
            return self.default_provider

        # Extraire le préfixe (2 chiffres après +243)
        prefix = phone_number[4:6]

        return self.PREFIX_MAPPING.get(prefix, self.default_provider)

    async def send_sms(
        self,
        phone_number: str,
        message: str,
        sender_id: Optional[str] = None,
        force_provider: Optional[str] = None,
    ) -> NotificationResult:
        """
        Envoie un SMS en utilisant le provider approprié.

        Args:
            phone_number: Numéro destinataire
            message: Contenu du SMS
            sender_id: ID d'expéditeur (optionnel)
            force_provider: Forcer un provider spécifique (optionnel)

        Returns:
            NotificationResult avec statut
        """
        # Déterminer le provider à utiliser
        provider_name = force_provider or self.detect_operator(phone_number)
        provider = self.providers.get(provider_name)

        if not provider:
            provider = self.providers.get(self.default_provider)

        logger.info(f"Sending SMS to {phone_number} via {provider_name}")

        # Essayer d'envoyer avec le provider principal
        result = await provider.send_sms(phone_number, message, sender_id)

        # Si échec et ce n'est pas déjà Twilio, essayer avec Twilio
        if not result.success and provider_name != "twilio":
            logger.warning(f"{provider_name} failed, trying Twilio fallback")
            twilio = self.providers.get("twilio")
            if twilio:
                result = await twilio.send_sms(phone_number, message, sender_id)
                if result.success:
                    # Ajouter une note sur le fallback
                    result.message_id = f"FALLBACK-TWILIO:{result.message_id}"

        return result
