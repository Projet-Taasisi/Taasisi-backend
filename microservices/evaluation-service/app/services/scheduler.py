"""
Service de planification des tâches automatisées pour les notifications et autres tâches périodiques
"""
import logging
import asyncio
from datetime import datetime, time, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

from ..db.database import SessionLocal
from ..services.notification_service import (
    send_deadline_reminders_to_teachers,
    detect_performance_drops
)

logger = logging.getLogger("evaluation-service.scheduler")

# Singleton pour le planificateur
scheduler = None


def get_scheduler():
    """Retourne l'instance du planificateur, en la créant si nécessaire"""
    global scheduler
    if scheduler is None:
        scheduler = AsyncIOScheduler()
    return scheduler


async def rappel_echeances_notes():
    """
    Fonction exécutée quotidiennement pour envoyer des rappels 
    aux enseignants concernant les échéances de remise des notes
    """
    logger.info("Exécution du rappel d'échéances de notes")
    try:
        db = SessionLocal()
        try:
            stats = await send_deadline_reminders_to_teachers(db)
            logger.info(f"Rappels d'échéances envoyés: {stats}")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi des rappels d'échéances: {str(e)}")


async def detection_baisses_performance():
    """
    Fonction exécutée après la publication des périodes
    pour détecter les baisses significatives de performance
    """
    logger.info("Exécution de la détection des baisses de performance")
    try:
        db = SessionLocal()
        try:
            stats = await detect_performance_drops(db)
            logger.info(f"Détection des baisses de performance: {stats}")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Erreur lors de la détection des baisses de performance: {str(e)}")


def init_scheduler():
    """
    Initialise et démarre le planificateur avec les tâches automatisées
    """
    scheduler = get_scheduler()
    
    # Rappel quotidien d'échéances à 8h du matin
    scheduler.add_job(
        rappel_echeances_notes,
        CronTrigger(hour=8, minute=0),
        id="rappel_echeances",
        replace_existing=True
    )
    
    # Détection des baisses de performance tous les jours à minuit
    # Dans un environnement réel, cette tâche serait plutôt déclenchée
    # par un événement de publication de période
    scheduler.add_job(
        detection_baisses_performance,
        CronTrigger(hour=0, minute=0),
        id="detection_baisses",
        replace_existing=True
    )
    
    # Démarrer le planificateur s'il n'est pas déjà en cours d'exécution
    if not scheduler.running:
        scheduler.start()
        logger.info("Planificateur de tâches démarré avec succès")
    
    return scheduler


def shutdown_scheduler():
    """Arrête proprement le planificateur"""
    global scheduler
    if scheduler and scheduler.running:
        scheduler.shutdown()
        logger.info("Planificateur de tâches arrêté")
        scheduler = None
