"""
Providers Email pour le SaaS Taasisi.

Ce module contient les implémentations pour l'envoi d'emails :
1. SendGrid - Recommandé pour la production (fiable, analytics)
2. Mailgun - Alternative populaire
3. SMTP - Pour les tests ou l'auto-hébergement

Configuration requise :
- SENDGRID_API_KEY : Clé API SendGrid
- MAILGUN_API_KEY : Clé API Mailgun
- MAILGUN_DOMAIN : Domaine Mailgun
- SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD : Config SMTP
"""

import os
import logging
import httpx
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from datetime import datetime
from dataclasses import dataclass

from .notifications import (
    EmailProvider,
    NotificationResult,
    NotificationChannel,
    NotificationStatus,
)

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================


@dataclass
class EmailProviderConfig:
    """Configuration pour un provider email."""

    api_key: str
    domain: Optional[str] = None
    from_email: str = "noreply@taasisi.com"
    from_name: str = "Taasisi"
    timeout: int = 30


# =============================================================================
# PROVIDER - SendGrid
# =============================================================================


class SendGridEmailProvider(EmailProvider):
    """
    Provider Email SendGrid.

    Documentation : https://docs.sendgrid.com/api-reference/mail-send/mail-send

    Configuration :
    - SENDGRID_API_KEY : Clé API
    - SENDGRID_FROM_EMAIL : Email d'expédition vérifié

    Avantages :
    - Très fiable avec bon taux de délivrance
    - Analytics détaillées
    - Templates dynamiques
    - Gratuit jusqu'à 100 emails/jour
    """

    def __init__(self, config: Optional[EmailProviderConfig] = None):
        self.config = config or EmailProviderConfig(
            api_key=os.getenv("SENDGRID_API_KEY", ""),
            from_email=os.getenv("SENDGRID_FROM_EMAIL", "noreply@taasisi.com"),
        )
        self.base_url = "https://api.sendgrid.com/v3"

    async def send_email(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_text: Optional[str] = None,
        from_email: Optional[str] = None,
    ) -> NotificationResult:
        """
        Envoie un email via SendGrid.
        """
        if not self.config.api_key:
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message="SendGrid non configuré. Vérifiez SENDGRID_API_KEY.",
            )

        try:
            payload = {
                "personalizations": [{"to": [{"email": to_email}], "subject": subject}],
                "from": {
                    "email": from_email or self.config.from_email,
                    "name": self.config.from_name,
                },
                "content": [],
            }

            # Ajouter le contenu texte si fourni
            if body_text:
                payload["content"].append({"type": "text/plain", "value": body_text})

            # Ajouter le contenu HTML
            payload["content"].append({"type": "text/html", "value": body_html})

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/mail/send",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.config.api_key}",
                        "Content-Type": "application/json",
                    },
                    timeout=self.config.timeout,
                )

                # SendGrid retourne 202 pour succès
                if response.status_code == 202:
                    # L'ID est dans les headers X-Message-Id
                    message_id = response.headers.get("X-Message-Id", "")

                    logger.info(f"SendGrid email sent to {to_email}: {message_id}")

                    return NotificationResult(
                        channel=NotificationChannel.EMAIL,
                        status=NotificationStatus.SENT,
                        message_id=message_id,
                        sent_at=datetime.now(),
                    )

                error_msg = response.text
                logger.error(f"SendGrid failed: {response.status_code} - {error_msg}")

                return NotificationResult(
                    channel=NotificationChannel.EMAIL,
                    status=NotificationStatus.FAILED,
                    error_message=f"SendGrid: {response.status_code}",
                )

        except Exception as e:
            logger.error(f"SendGrid error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )


# =============================================================================
# PROVIDER - Mailgun
# =============================================================================


class MailgunEmailProvider(EmailProvider):
    """
    Provider Email Mailgun.

    Documentation : https://documentation.mailgun.com/en/latest/api-sending-messages.html

    Configuration :
    - MAILGUN_API_KEY : Clé API
    - MAILGUN_DOMAIN : Domaine vérifié (ex: mail.taasisi.com)
    """

    def __init__(self, config: Optional[EmailProviderConfig] = None):
        self.config = config or EmailProviderConfig(
            api_key=os.getenv("MAILGUN_API_KEY", ""),
            domain=os.getenv("MAILGUN_DOMAIN", ""),
            from_email=os.getenv("MAILGUN_FROM_EMAIL", "noreply@taasisi.com"),
        )
        self.base_url = "https://api.mailgun.net/v3"

    async def send_email(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_text: Optional[str] = None,
        from_email: Optional[str] = None,
    ) -> NotificationResult:
        """Envoie un email via Mailgun."""

        if not self.config.api_key or not self.config.domain:
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message="Mailgun non configuré. Vérifiez MAILGUN_API_KEY et MAILGUN_DOMAIN.",
            )

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/{self.config.domain}/messages",
                    data={
                        "from": f"{self.config.from_name} <{from_email or self.config.from_email}>",
                        "to": to_email,
                        "subject": subject,
                        "text": body_text or "",
                        "html": body_html,
                    },
                    auth=("api", self.config.api_key),
                    timeout=self.config.timeout,
                )

                if response.status_code == 200:
                    data = response.json()
                    message_id = data.get("id", "")

                    logger.info(f"Mailgun email sent to {to_email}: {message_id}")

                    return NotificationResult(
                        channel=NotificationChannel.EMAIL,
                        status=NotificationStatus.SENT,
                        message_id=message_id,
                        sent_at=datetime.now(),
                    )

                error_msg = response.json().get("message", "Unknown")
                logger.error(f"Mailgun failed: {error_msg}")

                return NotificationResult(
                    channel=NotificationChannel.EMAIL,
                    status=NotificationStatus.FAILED,
                    error_message=f"Mailgun: {error_msg}",
                )

        except Exception as e:
            logger.error(f"Mailgun error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )


# =============================================================================
# PROVIDER - SMTP (Pour tests ou self-hosted)
# =============================================================================


class SMTPEmailProvider(EmailProvider):
    """
    Provider Email SMTP standard.

    Utile pour :
    - Tests en développement (avec mailtrap.io, mailhog, etc.)
    - Serveurs mail self-hosted
    - Gmail avec mot de passe d'application

    Configuration :
    - SMTP_HOST : Hôte SMTP (ex: smtp.gmail.com)
    - SMTP_PORT : Port (587 pour TLS, 465 pour SSL)
    - SMTP_USER : Nom d'utilisateur
    - SMTP_PASSWORD : Mot de passe
    - SMTP_USE_TLS : Utiliser TLS (true/false)
    """

    def __init__(self):
        self.host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        self.port = int(os.getenv("SMTP_PORT", "587"))
        self.user = os.getenv("SMTP_USER", "")
        self.password = os.getenv("SMTP_PASSWORD", "")
        self.use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
        self.from_email = os.getenv("SMTP_FROM_EMAIL", "noreply@taasisi.com")
        self.from_name = "Taasisi"

    async def send_email(
        self,
        to_email: str,
        subject: str,
        body_html: str,
        body_text: Optional[str] = None,
        from_email: Optional[str] = None,
    ) -> NotificationResult:
        """Envoie un email via SMTP."""

        if not self.user or not self.password:
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message="SMTP non configuré. Vérifiez SMTP_USER et SMTP_PASSWORD.",
            )

        try:
            # Créer le message
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{self.from_name} <{from_email or self.from_email}>"
            msg["To"] = to_email

            # Ajouter les parties
            if body_text:
                msg.attach(MIMEText(body_text, "plain", "utf-8"))
            msg.attach(MIMEText(body_html, "html", "utf-8"))

            # Envoyer (synchrone, mais rapide)
            if self.use_tls:
                server = smtplib.SMTP(self.host, self.port)
                server.starttls()
            else:
                server = smtplib.SMTP_SSL(self.host, self.port)

            server.login(self.user, self.password)
            server.sendmail(from_email or self.from_email, to_email, msg.as_string())
            server.quit()

            message_id = f"SMTP-{datetime.now().strftime('%Y%m%d%H%M%S')}"

            logger.info(f"SMTP email sent to {to_email}: {message_id}")

            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.SENT,
                message_id=message_id,
                sent_at=datetime.now(),
            )

        except smtplib.SMTPAuthenticationError:
            logger.error("SMTP authentication failed")
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message="SMTP: Échec d'authentification",
            )
        except Exception as e:
            logger.error(f"SMTP error: {str(e)}")
            return NotificationResult(
                channel=NotificationChannel.EMAIL,
                status=NotificationStatus.FAILED,
                error_message=str(e),
            )
