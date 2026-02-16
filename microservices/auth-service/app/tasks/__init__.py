"""
Module tasks pour les tâches Celery asynchrones.

Ce module contient les tâches planifiées exécutées par Celery Beat pour :
- L'automatisation de la gestion des impayés
- Les rappels de paiement
- D'autres tâches de maintenance périodiques

Usage :
    Lancer le worker Celery :
    $ celery -A app.tasks.celery_tasks worker --loglevel=info

    Lancer le scheduler Celery Beat :
    $ celery -A app.tasks.celery_tasks beat --loglevel=info
"""

from .celery_tasks import celery_app, check_and_process_unpaid, send_payment_reminder

__all__ = [
    "celery_app",
    "check_and_process_unpaid",
    "send_payment_reminder",
]
