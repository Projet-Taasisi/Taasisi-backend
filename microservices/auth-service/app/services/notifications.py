"""
Service de notifications pour le module SuperAdmin Taasisi.

Ce module gère l'envoi de notifications aux administrateurs d'écoles :
- SMS via les API Mobile Money (Orange, Airtel, M-Pesa, Vodacom) - À intégrer
- Email via SMTP ou service tiers (SendGrid, Mailgun) - À intégrer
- WhatsApp via WhatsApp Business API - À intégrer

Pour la RDC, les canaux prioritaires sont :
1. SMS (le plus fiable, fonctionne même sans internet)
   - Orange Money (Orange RDC)
   - Airtel Money (Airtel RDC)
   - M-Pesa (Vodacom RDC) - très populaire à l'Est
2. WhatsApp (très populaire, mais nécessite data)
3. Email (moins utilisé, mais nécessaire pour les professionnels)

Architecture :
- NotificationService : Point d'entrée principal
- SMSProvider : Abstraction pour les différents fournisseurs SMS
- EmailProvider : Abstraction pour les services email
"""

import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from enum import Enum
from dataclasses import dataclass
from datetime import datetime

# Configuration du logger
logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS ET DATACLASSES
# =============================================================================


class NotificationChannel(str, Enum):
    """Canaux de notification disponibles."""

    SMS = "sms"
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    IN_APP = "in_app"


class NotificationStatus(str, Enum):
    """Statuts d'une notification."""

    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"


@dataclass
class NotificationResult:
    """Résultat de l'envoi d'une notification."""

    channel: NotificationChannel
    status: NotificationStatus
    message_id: Optional[str] = None
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None

    @property
    def success(self) -> bool:
        return self.status in [NotificationStatus.SENT, NotificationStatus.DELIVERED]


# =============================================================================
# PROVIDERS ABSTRAITS
# =============================================================================


class SMSProvider(ABC):
    """
    Interface abstraite pour les fournisseurs SMS.

    Implémentations prévues pour la RDC :
    - OrangeSMSProvider : Orange Money API (Orange RDC)
    - AirtelSMSProvider : Airtel Money API (Airtel RDC)
    - MPesaSMSProvider : M-Pesa API (Vodacom RDC) - populaire à l'Est
    - TwilioSMSProvider : Twilio (backup international)
    """

    @abstractmethod
    async def send_sms(
        self, phone_number: str, message: str, sender_id: Optional[str] = None
    ) -> NotificationResult:
        """Envoie un SMS."""
        pass

    @abstractmethod
    async def check_balance(self) -> float:
        """Vérifie le solde SMS disponible."""
        pass


class EmailProvider(ABC):
    """
    Interface abstraite pour les fournisseurs Email.

    Implémentations prévues :
    - SMTPProvider : SMTP classique (Gmail, etc.)
    - SendGridProvider : SendGrid API
    - MailgunProvider : Mailgun API
    """

    @abstractmethod
    async def send_email(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_text: Optional[str] = None,
        from_email: Optional[str] = None,
    ) -> NotificationResult:
        """Envoie un email."""
        pass


# =============================================================================
# IMPLÉMENTATIONS MOCK (Pour développement / tests)
# =============================================================================


class MockSMSProvider(SMSProvider):
    """
    Provider SMS factice pour le développement et les tests.

    Simule l'envoi de SMS sans réellement les envoyer.
    Les messages sont loggés pour le débogage.
    """

    def __init__(self):
        self.sent_messages: List[Dict[str, Any]] = []

    async def send_sms(
        self, phone_number: str, message: str, sender_id: Optional[str] = None
    ) -> NotificationResult:
        """Simule l'envoi d'un SMS."""

        # Valider le format du numéro congolais
        if not phone_number.startswith("+243"):
            logger.warning(f"Numéro invalide (doit commencer par +243): {phone_number}")
            return NotificationResult(
                channel=NotificationChannel.SMS,
                status=NotificationStatus.FAILED,
                error_message="Numéro de téléphone invalide. Format requis: +243XXXXXXXXX",
            )

        # Simuler l'envoi
        message_id = f"MOCK-SMS-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        # Logger le message pour le débogage
        logger.info(
            f"[MOCK SMS] To: {phone_number} | Message: {message[:50]}... | ID: {message_id}"
        )

        # Stocker le message pour les tests
        self.sent_messages.append(
            {
                "phone": phone_number,
                "message": message,
                "sender_id": sender_id,
                "message_id": message_id,
                "sent_at": datetime.now(),
            }
        )

        return NotificationResult(
            channel=NotificationChannel.SMS,
            status=NotificationStatus.SENT,
            message_id=message_id,
            sent_at=datetime.now(),
        )

    async def check_balance(self) -> float:
        """Retourne un solde fictif."""
        return 1000.0  # 1000 SMS disponibles


class MockEmailProvider(EmailProvider):
    """
    Provider Email factice pour le développement et les tests.

    Simule l'envoi d'emails sans réellement les envoyer.
    Les emails sont loggés pour le débogage.
    """

    def __init__(self):
        self.sent_emails: List[Dict[str, Any]] = []

    async def send_email(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_text: Optional[str] = None,
        from_email: Optional[str] = None,
    ) -> NotificationResult:
        """Simule l'envoi d'un email."""

        message_id = f"MOCK-EMAIL-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        # Logger l'email pour le débogage
        logger.info(
            f"[MOCK EMAIL] To: {to_email} | Subject: {subject} | ID: {message_id}"
        )

        # Stocker l'email pour les tests
        self.sent_emails.append(
            {
                "to": to_email,
                "subject": subject,
                "body_html": body_html,
                "body_text": body_text,
                "from": from_email or "noreply@taasisi.com",
                "message_id": message_id,
                "sent_at": datetime.now(),
            }
        )

        return NotificationResult(
            channel=NotificationChannel.EMAIL,
            status=NotificationStatus.SENT,
            message_id=message_id,
            sent_at=datetime.now(),
        )


# =============================================================================
# SERVICE PRINCIPAL DE NOTIFICATIONS
# =============================================================================


class NotificationService:
    """
    Service principal de notifications pour Taasisi.

    Gère l'envoi de notifications multi-canal aux utilisateurs.
    Utilise des providers configurables pour chaque canal.

    Usage:
        service = NotificationService()

        # Envoyer un SMS d'activation
        result = await service.send_activation_sms(
            phone="+243812345678",
            school_name="Lycée Lumumba",
            temp_password="Taasisi2026!Abc"
        )

        # Envoyer un email de bienvenue
        result = await service.send_welcome_email(
            email="directeur@lumumba.cd",
            school_name="Lycée Lumumba",
            admin_name="Jean Kabila"
        )
    """

    def __init__(
        self,
        sms_provider: Optional[SMSProvider] = None,
        email_provider: Optional[EmailProvider] = None,
    ):
        """
        Initialise le service de notifications.

        Args:
            sms_provider: Provider SMS (défaut: MockSMSProvider)
            email_provider: Provider Email (défaut: MockEmailProvider)
        """
        self.sms_provider = sms_provider or MockSMSProvider()
        self.email_provider = email_provider or MockEmailProvider()
        self.sender_id = "TAASISI"  # ID d'expéditeur pour les SMS

    # -------------------------------------------------------------------------
    # SMS - Activation de compte
    # -------------------------------------------------------------------------

    async def send_activation_sms(
        self, phone: str, school_name: str, temp_password: str
    ) -> NotificationResult:
        """
        Envoie un SMS d'activation à un nouvel administrateur d'école.

        Le message contient :
        - Le nom de l'école
        - Le mot de passe temporaire
        - Un lien vers l'application

        Args:
            phone: Numéro de téléphone (+243XXXXXXXXX)
            school_name: Nom de l'école
            temp_password: Mot de passe temporaire

        Returns:
            NotificationResult avec le statut de l'envoi
        """
        message = (
            f"Bienvenue sur Taasisi!\n"
            f"École: {school_name}\n"
            f"Votre mot de passe: {temp_password}\n"
            f"Connectez-vous sur app.taasisi.com"
        )

        logger.info(f"Envoi SMS d'activation à {phone} pour {school_name}")

        return await self.sms_provider.send_sms(
            phone_number=phone, message=message, sender_id=self.sender_id
        )

    async def send_password_reset_sms(
        self, phone: str, new_password: str
    ) -> NotificationResult:
        """
        Envoie un SMS de réinitialisation de mot de passe.

        Args:
            phone: Numéro de téléphone
            new_password: Nouveau mot de passe temporaire

        Returns:
            NotificationResult
        """
        message = (
            f"Taasisi - Nouveau mot de passe\n"
            f"Votre code: {new_password}\n"
            f"Changez-le après connexion."
        )

        logger.info(f"Envoi SMS reset password à {phone}")

        return await self.sms_provider.send_sms(
            phone_number=phone, message=message, sender_id=self.sender_id
        )

    async def send_suspension_sms(
        self, phone: str, school_name: str, reason: str
    ) -> NotificationResult:
        """
        Envoie un SMS de notification de suspension.

        Args:
            phone: Numéro de téléphone de l'admin
            school_name: Nom de l'école suspendue
            reason: Raison de la suspension

        Returns:
            NotificationResult
        """
        message = (
            f"Taasisi - Compte suspendu\n"
            f"École: {school_name}\n"
            f"Raison: {reason}\n"
            f"Contactez-nous: +243999999999"
        )

        logger.info(f"Envoi SMS suspension à {phone}")

        return await self.sms_provider.send_sms(
            phone_number=phone, message=message, sender_id=self.sender_id
        )

    # -------------------------------------------------------------------------
    # EMAIL - Templates
    # -------------------------------------------------------------------------

    async def send_welcome_email(
        self,
        email: str,
        school_name: str,
        admin_name: str,
        temp_password: str,
        activation_link: str,
    ) -> NotificationResult:
        """
        Envoie un email de bienvenue à un nouvel administrateur.

        Args:
            email: Adresse email de l'admin
            school_name: Nom de l'école
            admin_name: Nom de l'administrateur
            temp_password: Mot de passe temporaire
            activation_link: Lien d'activation

        Returns:
            NotificationResult
        """
        subject = f"🎉 Bienvenue sur Taasisi - {school_name}"

        body_html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
                .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
                .button {{ display: inline-block; background: #667eea; color: white; padding: 15px 30px; text-decoration: none; border-radius: 5px; margin: 20px 0; }}
                .credentials {{ background: #fff; padding: 15px; border-left: 4px solid #667eea; margin: 20px 0; }}
                .footer {{ text-align: center; color: #888; font-size: 12px; margin-top: 20px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🎓 Bienvenue sur Taasisi</h1>
                    <p>Plateforme de Gestion Scolaire</p>
                </div>
                <div class="content">
                    <p>Bonjour <strong>{admin_name}</strong>,</p>
                    
                    <p>Votre école <strong>{school_name}</strong> a été créée avec succès sur la plateforme Taasisi.</p>
                    
                    <div class="credentials">
                        <p><strong>Vos identifiants de connexion :</strong></p>
                        <p>📧 Email : {email}</p>
                        <p>🔐 Mot de passe temporaire : <code>{temp_password}</code></p>
                    </div>
                    
                    <p>⚠️ <strong>Important :</strong> Changez votre mot de passe dès votre première connexion.</p>
                    
                    <p style="text-align: center;">
                        <a href="{activation_link}" class="button">Activer mon compte</a>
                    </p>
                    
                    <p>Si vous avez des questions, notre équipe support est disponible :</p>
                    <ul>
                        <li>📞 WhatsApp : +243 999 999 999</li>
                        <li>📧 Email : support@taasisi.com</li>
                    </ul>
                    
                    <p>Cordialement,<br>L'équipe Taasisi</p>
                </div>
                <div class="footer">
                    <p>© 2026 Taasisi - Plateforme de Gestion Scolaire pour la RDC</p>
                </div>
            </div>
        </body>
        </html>
        """

        body_text = f"""
Bienvenue sur Taasisi - {school_name}

Bonjour {admin_name},

Votre école {school_name} a été créée avec succès.

Vos identifiants :
- Email : {email}
- Mot de passe temporaire : {temp_password}

Activez votre compte : {activation_link}

Support : +243 999 999 999 / support@taasisi.com

L'équipe Taasisi
        """

        logger.info(f"Envoi email de bienvenue à {email}")

        return await self.email_provider.send_email(
            to_email=email,
            subject=subject,
            body_html=body_html,
            body_text=body_text,
            from_email="noreply@taasisi.com",
        )

    async def send_password_reset_email(
        self, email: str, admin_name: str, new_password: str
    ) -> NotificationResult:
        """
        Envoie un email de réinitialisation de mot de passe.
        """
        subject = "🔐 Taasisi - Réinitialisation de votre mot de passe"

        body_html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #667eea; color: white; padding: 20px; text-align: center; border-radius: 10px 10px 0 0; }}
                .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
                .password-box {{ background: #fff; padding: 20px; border: 2px dashed #667eea; text-align: center; margin: 20px 0; font-size: 24px; letter-spacing: 2px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2>🔐 Nouveau mot de passe</h2>
                </div>
                <div class="content">
                    <p>Bonjour {admin_name},</p>
                    
                    <p>Votre mot de passe a été réinitialisé par notre équipe support.</p>
                    
                    <div class="password-box">
                        <strong>{new_password}</strong>
                    </div>
                    
                    <p>⚠️ <strong>Changez ce mot de passe immédiatement après votre connexion.</strong></p>
                    
                    <p>Si vous n'avez pas demandé cette réinitialisation, contactez-nous immédiatement.</p>
                    
                    <p>L'équipe Taasisi</p>
                </div>
            </div>
        </body>
        </html>
        """

        logger.info(f"Envoi email reset password à {email}")

        return await self.email_provider.send_email(
            to_email=email,
            subject=subject,
            body_html=body_html,
            from_email="security@taasisi.com",
        )

    # -------------------------------------------------------------------------
    # Multi-canal
    # -------------------------------------------------------------------------

    async def send_activation_notifications(
        self,
        phone: str,
        email: str,
        school_name: str,
        admin_name: str,
        temp_password: str,
        activation_link: str,
        channels: List[NotificationChannel] = None,
    ) -> Dict[NotificationChannel, NotificationResult]:
        """
        Envoie les notifications d'activation sur plusieurs canaux.

        Args:
            phone: Numéro de téléphone
            email: Adresse email
            school_name: Nom de l'école
            admin_name: Nom de l'admin
            temp_password: Mot de passe temporaire
            activation_link: Lien d'activation
            channels: Canaux à utiliser (défaut: SMS + Email)

        Returns:
            Dict avec le résultat pour chaque canal
        """
        if channels is None:
            channels = [NotificationChannel.SMS, NotificationChannel.EMAIL]

        results = {}

        if NotificationChannel.SMS in channels:
            results[NotificationChannel.SMS] = await self.send_activation_sms(
                phone=phone, school_name=school_name, temp_password=temp_password
            )

        if NotificationChannel.EMAIL in channels:
            results[NotificationChannel.EMAIL] = await self.send_welcome_email(
                email=email,
                school_name=school_name,
                admin_name=admin_name,
                temp_password=temp_password,
                activation_link=activation_link,
            )

        return results


# =============================================================================
# INSTANCE GLOBALE
# =============================================================================

# Instance par défaut du service de notifications
# En production, remplacer les MockProviders par de vrais providers
notification_service = NotificationService()
