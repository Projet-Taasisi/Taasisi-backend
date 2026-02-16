"""
Tâches Celery pour l'automatisation du module SuperAdmin.

Ce module contient les tâches planifiées pour la gestion automatique des impayés :
- Rappels automatiques (J+7 après expiration)
- Limitations de fonctionnalités (J+15)
- Suspensions automatiques (J+30)

Configuration Celery Beat :
Ajouter dans celery_config.py ou directement dans le fichier de configuration Celery :

CELERY_BEAT_SCHEDULE = {
    'check-unpaid-daily': {
        'task': 'app.tasks.celery_tasks.check_and_process_unpaid',
        'schedule': crontab(hour=8, minute=0),  # Tous les jours à 8h
    },
}
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from celery import Celery

# Configuration Celery (à adapter selon votre configuration)
# En production, utiliser Redis ou RabbitMQ comme broker
import os

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

celery_app = Celery(
    "auth_service_tasks",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
)

# Configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Africa/Lubumbashi",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes max
)

logger = logging.getLogger(__name__)


# =============================================================================
# TÂCHE - Vérification et traitement automatique des impayés
# =============================================================================


@celery_app.task(bind=True, name="app.tasks.celery_tasks.check_and_process_unpaid")
def check_and_process_unpaid(self, dry_run: bool = False):
    """
    Tâche quotidienne pour gérer les impayés automatiquement.

    Processus :
    1. Récupère toutes les écoles avec abonnements expirés
    2. Catégorise par durée d'impayé (J+1-14, J+15-30, J+31+)
    3. Exécute les actions appropriées :
       - J+7 : Envoie un rappel par email
       - J+14 : Deuxième rappel
       - J+15 : Applique les limitations
       - J+30 : Suspend l'école

    Args:
        dry_run: Si True, ne fait que logger sans exécuter les actions
    """
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.future import select
    from sqlalchemy import and_

    from ..core.config import settings
    from ..models.ecole import (
        Ecole,
        Abonnement,
        AuditLog,
        StatutEcoleEnum,
        StatutAbonnementEnum,
        ActionAuditEnum,
        CriticiteAuditEnum,
    )

    async def _process_unpaid():
        """Fonction async interne pour traiter les impayés."""
        # Créer une session de base de données
        engine = create_async_engine(settings.DATABASE_URL, echo=False)
        async_session = sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )

        async with async_session() as db:
            now = datetime.now(timezone.utc)

            # Récupérer les abonnements expirés
            from sqlalchemy.orm import selectinload

            result = await db.execute(
                select(Abonnement)
                .options(selectinload(Abonnement.ecole).selectinload(Ecole.admin))
                .where(
                    and_(
                        Abonnement.date_fin < now,
                        Abonnement.statut.in_(
                            [
                                StatutAbonnementEnum.ACTIF,
                                StatutAbonnementEnum.LIMITE,
                            ]
                        ),
                    )
                )
            )
            abonnements_expires = result.scalars().all()

            stats = {
                "rappels_envoyes": 0,
                "limitations_appliquees": 0,
                "suspensions_executees": 0,
                "erreurs": 0,
            }

            for abo in abonnements_expires:
                if not abo.ecole or abo.ecole.statut == StatutEcoleEnum.SUPPRIME:
                    continue

                jours_impayes = (now - abo.date_fin).days
                ecole = abo.ecole

                try:
                    # J+7 ou J+14 : Envoyer un rappel
                    if jours_impayes in [7, 14]:
                        if not dry_run and ecole.admin and ecole.admin.email:
                            from ..services.email_providers import SendGridEmailProvider

                            email_provider = SendGridEmailProvider()
                            await email_provider.send_email(
                                to_email=ecole.admin.email,
                                subject=f"Taasisi - Rappel de paiement (J+{jours_impayes})",
                                body_html=f"""
                                <h2>Rappel de paiement</h2>
                                <p>Bonjour,</p>
                                <p>Votre abonnement Taasisi pour l'école <strong>{ecole.nom}</strong>
                                a expiré depuis {jours_impayes} jours.</p>
                                <p>Veuillez procéder au renouvellement pour éviter une interruption de service.</p>
                                <p>L'équipe Taasisi</p>
                                """,
                                body_text=f"Rappel : Votre abonnement Taasisi a expiré depuis {jours_impayes} jours.",
                            )

                            # Logger l'action
                            audit = AuditLog(
                                action=ActionAuditEnum.RAPPEL_IMPAYE,
                                cible_type="ecole",
                                cible_id=ecole.id,
                                cible_nom=ecole.nom,
                                details={
                                    "jours_impayes": jours_impayes,
                                    "type": "automatique",
                                },
                                criticite=CriticiteAuditEnum.INFO,
                                acteur_email="system@taasisi.com",
                            )
                            db.add(audit)

                        stats["rappels_envoyes"] += 1
                        logger.info(
                            f"[{'DRY-RUN' if dry_run else 'ACTION'}] Rappel J+{jours_impayes} "
                            f"envoyé à {ecole.nom}"
                        )

                    # J+15 : Appliquer les limitations
                    elif (
                        jours_impayes == 15
                        and abo.statut != StatutAbonnementEnum.LIMITE
                    ):
                        if not dry_run:
                            abo.statut = StatutAbonnementEnum.LIMITE

                            audit = AuditLog(
                                action=ActionAuditEnum.LIMITATION_APPLIQUEE,
                                cible_type="ecole",
                                cible_id=ecole.id,
                                cible_nom=ecole.nom,
                                details={
                                    "jours_impayes": jours_impayes,
                                    "type": "automatique",
                                },
                                criticite=CriticiteAuditEnum.WARNING,
                                acteur_email="system@taasisi.com",
                            )
                            db.add(audit)

                        stats["limitations_appliquees"] += 1
                        logger.info(
                            f"[{'DRY-RUN' if dry_run else 'ACTION'}] Limitation appliquée "
                            f"à {ecole.nom} (J+{jours_impayes})"
                        )

                    # J+30 : Suspendre l'école
                    elif (
                        jours_impayes >= 30 and ecole.statut != StatutEcoleEnum.SUSPENDU
                    ):
                        if not dry_run:
                            ecole.statut = StatutEcoleEnum.SUSPENDU
                            ecole.date_suspension = now

                            audit = AuditLog(
                                action=ActionAuditEnum.ECOLE_SUSPENDUE,
                                cible_type="ecole",
                                cible_id=ecole.id,
                                cible_nom=ecole.nom,
                                details={
                                    "raison": "Impayé automatique (J+30)",
                                    "jours_impayes": jours_impayes,
                                    "type": "automatique",
                                },
                                criticite=CriticiteAuditEnum.CRITICAL,
                                acteur_email="system@taasisi.com",
                            )
                            db.add(audit)

                        stats["suspensions_executees"] += 1
                        logger.warning(
                            f"[{'DRY-RUN' if dry_run else 'ACTION'}] Suspension appliquée "
                            f"à {ecole.nom} (J+{jours_impayes})"
                        )

                except Exception as e:
                    stats["erreurs"] += 1
                    logger.error(f"Erreur traitement impayé {ecole.nom}: {e}")

            if not dry_run:
                await db.commit()

            logger.info(
                f"Traitement impayés terminé: "
                f"{stats['rappels_envoyes']} rappels, "
                f"{stats['limitations_appliquees']} limitations, "
                f"{stats['suspensions_executees']} suspensions, "
                f"{stats['erreurs']} erreurs"
            )

            return stats

    # Exécuter la coroutine
    return asyncio.get_event_loop().run_until_complete(_process_unpaid())


@celery_app.task(bind=True, name="app.tasks.celery_tasks.send_payment_reminder")
def send_payment_reminder(self, ecole_id: int, admin_email: str, jours_impayes: int):
    """
    Tâche pour envoyer un rappel de paiement individuel.

    Peut être utilisée manuellement ou déclenchée par le système.

    Args:
        ecole_id: ID de l'école
        admin_email: Email de l'administrateur
        jours_impayes: Nombre de jours depuis l'expiration
    """
    import asyncio

    async def _send_reminder():
        from ..services.email_providers import SendGridEmailProvider

        email_provider = SendGridEmailProvider()
        result = await email_provider.send_email(
            to_email=admin_email,
            subject=f"Taasisi - Rappel de paiement",
            body_html=f"""
            <h2>Rappel de paiement</h2>
            <p>Votre abonnement a expiré depuis {jours_impayes} jours.</p>
            <p>Veuillez procéder au renouvellement.</p>
            """,
            body_text=f"Rappel : Votre abonnement a expiré depuis {jours_impayes} jours.",
        )
        return result.status.value == "sent"

    return asyncio.get_event_loop().run_until_complete(_send_reminder())


# =============================================================================
# CONFIGURATION CELERY BEAT
# =============================================================================

# Configuration du planning des tâches
# À importer dans votre configuration Celery principale

CELERY_BEAT_SCHEDULE = {
    # Vérification quotidienne des impayés à 8h00 (heure de Kinshasa)
    "check-unpaid-daily": {
        "task": "app.tasks.celery_tasks.check_and_process_unpaid",
        "schedule": {
            # crontab(hour=8, minute=0) équivalent en dict
            "hour": 8,
            "minute": 0,
        },
        "args": (False,),  # dry_run=False
    },
}
