"""
Planificateur de tâches pour le service de comptabilité
"""
import asyncio
import logging
import os
from datetime import datetime, time
import threading
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.tasks.rappels_approbation import envoyer_rappels_approbations_en_attente
from app.utils.security import log_security_event

# Configuration du logger
logger = logging.getLogger("comptabilite-service.scheduler")

# Singleton pour le planificateur
class TaskScheduler:
    """
    Planificateur de tâches pour exécuter des tâches périodiques
    Implémente le pattern Singleton
    """
    _instance = None
    _scheduler = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(TaskScheduler, cls).__new__(cls)
        return cls._instance
    
    def init(self):
        """Initialise le planificateur s'il n'est pas déjà initialisé"""
        if not self._initialized:
            self._scheduler = AsyncIOScheduler()
            self._initialized = True
            logger.info("Planificateur de tâches initialisé")
    
    def start(self):
        """Démarre le planificateur"""
        if not self._initialized:
            self.init()
        
        if not self._scheduler.running:
            self._scheduler.start()
            logger.info("Planificateur de tâches démarré")
            
            # Journaliser le démarrage
            log_security_event(
                "TASK_SCHEDULER_STARTED",
                {
                    "timestamp": datetime.now().isoformat(),
                    "pid": os.getpid(),
                    "thread": threading.current_thread().name
                },
                "INFO"
            )
    
    def stop(self):
        """Arrête le planificateur"""
        if self._scheduler and self._scheduler.running:
            self._scheduler.shutdown()
            logger.info("Planificateur de tâches arrêté")
            
            # Journaliser l'arrêt
            log_security_event(
                "TASK_SCHEDULER_STOPPED",
                {
                    "timestamp": datetime.now().isoformat(),
                    "pid": os.getpid(),
                    "thread": threading.current_thread().name
                },
                "INFO"
            )
    
    def schedule_rappels_approbation(self):
        """
        Planifie la tâche d'envoi de rappels pour les demandes d'approbation en attente
        Exécution tous les jours à 08:00
        """
        if not self._initialized:
            self.init()
        
        # Définir le déclencheur (tous les jours à 8h du matin)
        trigger = CronTrigger(hour=8, minute=0)
        
        # Ajouter la tâche au planificateur
        self._scheduler.add_job(
            envoyer_rappels_approbations_en_attente,
            trigger=trigger,
            id="rappels_approbation",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )
        
        logger.info("Tâche de rappels d'approbation planifiée (tous les jours à 08:00)")
    
    def schedule_task(self, task, trigger, task_id, **kwargs):
        """
        Planifie une tâche personnalisée
        
        Args:
            task: Fonction à exécuter
            trigger: Déclencheur (CronTrigger, IntervalTrigger, etc.)
            task_id: Identifiant unique pour la tâche
            **kwargs: Arguments supplémentaires pour add_job
        """
        if not self._initialized:
            self.init()
        
        self._scheduler.add_job(
            task,
            trigger=trigger,
            id=task_id,
            replace_existing=True,
            **kwargs
        )
        
        logger.info(f"Tâche {task_id} planifiée avec succès")
    
    @property
    def scheduler(self):
        """Retourne l'instance du planificateur"""
        if not self._initialized:
            self.init()
        return self._scheduler

# Fonction d'initialisation à appeler au démarrage de l'application
def init_scheduler():
    """
    Initialise et démarre le planificateur de tâches avec les tâches par défaut
    Retourne l'instance du planificateur
    """
    scheduler = TaskScheduler()
    scheduler.init()
    scheduler.schedule_rappels_approbation()
    
    # Ajouter d'autres tâches planifiées ici si nécessaire
    
    # Démarrer le planificateur
    scheduler.start()
    
    return scheduler
