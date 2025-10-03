"""
Système de métriques métier pour evaluation-service.

Ce module fournit des métriques et indicateurs clés pour le monitoring
des performances et de la santé du service d'évaluation.
"""
import time
import logging
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional
from functools import wraps
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest

from app.models.evaluation import Evaluation, Note, Bulletin
from app.models.validation import DemandeModificationNote, StatutDemandeModification
from app.db.database import get_async_db

logger = logging.getLogger("evaluation-service.metrics")

# Registre Prometheus personnalisé
REGISTRY = CollectorRegistry()

# Métriques de performance
REQUEST_COUNT = Counter(
    'evaluation_service_requests_total',
    'Nombre total de requêtes par endpoint',
    ['method', 'endpoint', 'status_code'],
    registry=REGISTRY
)

REQUEST_DURATION = Histogram(
    'evaluation_service_request_duration_seconds',
    'Durée des requêtes par endpoint',
    ['method', 'endpoint'],
    registry=REGISTRY
)

# Métriques métier - Évaluations
EVALUATIONS_CREATED = Counter(
    'evaluation_service_evaluations_created_total',
    'Nombre d\'évaluations créées',
    ['type_evaluation', 'ecole_id'],
    registry=REGISTRY
)

EVALUATIONS_VALIDATED = Counter(
    'evaluation_service_evaluations_validated_total',
    'Nombre d\'évaluations validées',
    ['ecole_id'],
    registry=REGISTRY
)

VALIDATION_DURATION = Histogram(
    'evaluation_service_validation_duration_hours',
    'Durée du processus de validation en heures',
    ['ecole_id'],
    buckets=[1, 6, 12, 24, 48, 72, 168],  # 1h à 1 semaine
    registry=REGISTRY
)

# Métriques métier - Notes
NOTES_CREATED = Counter(
    'evaluation_service_notes_created_total',
    'Nombre de notes créées',
    ['ecole_id'],
    registry=REGISTRY
)

NOTES_MODIFIED = Counter(
    'evaluation_service_notes_modified_total',
    'Nombre de notes modifiées',
    ['ecole_id', 'reason'],
    registry=REGISTRY
)

AVERAGE_GRADE = Gauge(
    'evaluation_service_average_grade',
    'Note moyenne par école et période',
    ['ecole_id', 'periode_id'],
    registry=REGISTRY
)

# Métriques métier - Bulletins
BULLETINS_GENERATED = Counter(
    'evaluation_service_bulletins_generated_total',
    'Nombre de bulletins générés',
    ['ecole_id', 'periode_id'],
    registry=REGISTRY
)

BULLETINS_PUBLISHED = Counter(
    'evaluation_service_bulletins_published_total',
    'Nombre de bulletins publiés',
    ['ecole_id', 'periode_id'],
    registry=REGISTRY
)

# Métriques métier - Demandes de modification
MODIFICATION_REQUESTS = Counter(
    'evaluation_service_modification_requests_total',
    'Nombre de demandes de modification',
    ['ecole_id', 'statut'],
    registry=REGISTRY
)

# Métriques de santé système
ACTIVE_CONNECTIONS = Gauge(
    'evaluation_service_active_db_connections',
    'Nombre de connexions DB actives',
    registry=REGISTRY
)

CACHE_HIT_RATE = Gauge(
    'evaluation_service_cache_hit_rate',
    'Taux de succès du cache',
    registry=REGISTRY
)


class MetricsCollector:
    """Collecteur de métriques métier."""
    
    def __init__(self):
        self.start_time = time.time()
    
    async def collect_business_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """
        Collecte les métriques métier principales.
        
        Args:
            db: Session de base de données
            
        Returns:
            Dictionnaire des métriques collectées
        """
        metrics = {}
        
        try:
            # Métriques d'évaluations
            metrics.update(await self._collect_evaluation_metrics(db))
            
            # Métriques de notes
            metrics.update(await self._collect_note_metrics(db))
            
            # Métriques de bulletins
            metrics.update(await self._collect_bulletin_metrics(db))
            
            # Métriques de validation
            metrics.update(await self._collect_validation_metrics(db))
            
            # Métriques de performance
            metrics.update(await self._collect_performance_metrics(db))
            
        except Exception as e:
            logger.error(f"Erreur lors de la collecte des métriques: {str(e)}")
            metrics["collection_error"] = str(e)
        
        return metrics
    
    async def _collect_evaluation_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """Collecte les métriques d'évaluations."""
        today = date.today()
        week_ago = today - timedelta(days=7)
        
        # Évaluations créées cette semaine
        query = select(func.count(Evaluation.id)).where(
            Evaluation.cree_le >= week_ago
        )
        result = await db.execute(query)
        evaluations_week = result.scalar()
        
        # Évaluations par statut
        query = select(
            Evaluation.statut,
            func.count(Evaluation.id)
        ).group_by(Evaluation.statut)
        result = await db.execute(query)
        evaluations_by_status = dict(result.fetchall())
        
        # Temps moyen de validation
        query = select(
            func.avg(
                func.extract('epoch', Evaluation.date_validation - Evaluation.cree_le) / 3600
            )
        ).where(
            and_(
                Evaluation.date_validation.isnot(None),
                Evaluation.cree_le >= week_ago
            )
        )
        result = await db.execute(query)
        avg_validation_time = result.scalar() or 0
        
        return {
            "evaluations_created_week": evaluations_week,
            "evaluations_by_status": evaluations_by_status,
            "avg_validation_time_hours": round(avg_validation_time, 2)
        }
    
    async def _collect_note_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """Collecte les métriques de notes."""
        today = date.today()
        week_ago = today - timedelta(days=7)
        
        # Notes créées cette semaine
        query = select(func.count(Note.id)).where(
            Note.cree_le >= week_ago
        )
        result = await db.execute(query)
        notes_week = result.scalar()
        
        # Note moyenne générale
        query = select(func.avg(Note.note)).where(
            Note.note.isnot(None)
        )
        result = await db.execute(query)
        avg_grade = result.scalar() or 0
        
        # Distribution des notes
        query = select(
            func.case(
                (Note.note < 10, 'insuffisant'),
                (Note.note < 14, 'passable'),
                (Note.note < 16, 'bien'),
                else_='excellent'
            ).label('category'),
            func.count(Note.id)
        ).where(
            Note.note.isnot(None)
        ).group_by('category')
        result = await db.execute(query)
        grade_distribution = dict(result.fetchall())
        
        return {
            "notes_created_week": notes_week,
            "average_grade": round(avg_grade, 2),
            "grade_distribution": grade_distribution
        }
    
    async def _collect_bulletin_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """Collecte les métriques de bulletins."""
        today = date.today()
        month_ago = today - timedelta(days=30)
        
        # Bulletins générés ce mois
        query = select(func.count(Bulletin.id)).where(
            Bulletin.cree_le >= month_ago
        )
        result = await db.execute(query)
        bulletins_month = result.scalar()
        
        # Bulletins publiés
        query = select(func.count(Bulletin.id)).where(
            and_(
                Bulletin.est_publie == True,
                Bulletin.cree_le >= month_ago
            )
        )
        result = await db.execute(query)
        bulletins_published = result.scalar()
        
        # Taux de publication
        publication_rate = (bulletins_published / bulletins_month * 100) if bulletins_month > 0 else 0
        
        return {
            "bulletins_generated_month": bulletins_month,
            "bulletins_published_month": bulletins_published,
            "publication_rate_percent": round(publication_rate, 2)
        }
    
    async def _collect_validation_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """Collecte les métriques de validation."""
        today = date.today()
        month_ago = today - timedelta(days=30)
        
        # Demandes de modification ce mois
        query = select(
            DemandeModificationNote.statut,
            func.count(DemandeModificationNote.id)
        ).where(
            DemandeModificationNote.cree_le >= month_ago
        ).group_by(DemandeModificationNote.statut)
        result = await db.execute(query)
        requests_by_status = dict(result.fetchall())
        
        # Temps moyen de traitement
        query = select(
            func.avg(
                func.extract('epoch', DemandeModificationNote.date_traitement - DemandeModificationNote.cree_le) / 3600
            )
        ).where(
            and_(
                DemandeModificationNote.date_traitement.isnot(None),
                DemandeModificationNote.cree_le >= month_ago
            )
        )
        result = await db.execute(query)
        avg_processing_time = result.scalar() or 0
        
        return {
            "modification_requests_by_status": requests_by_status,
            "avg_processing_time_hours": round(avg_processing_time, 2)
        }
    
    async def _collect_performance_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """Collecte les métriques de performance."""
        # Uptime du service
        uptime_seconds = time.time() - self.start_time
        uptime_hours = uptime_seconds / 3600
        
        return {
            "service_uptime_hours": round(uptime_hours, 2),
            "collection_timestamp": datetime.now().isoformat()
        }


# Instance globale du collecteur
metrics_collector = MetricsCollector()


def track_request_metrics(endpoint: str):
    """
    Décorateur pour tracker les métriques de requêtes.
    
    Args:
        endpoint: Nom de l'endpoint
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            status_code = 200
            
            try:
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                status_code = getattr(e, 'status_code', 500)
                raise
            finally:
                duration = time.time() - start_time
                REQUEST_COUNT.labels(
                    method='POST',  # Simplification
                    endpoint=endpoint,
                    status_code=status_code
                ).inc()
                REQUEST_DURATION.labels(
                    method='POST',
                    endpoint=endpoint
                ).observe(duration)
        
        return wrapper
    return decorator


def track_business_event(metric_counter, **labels):
    """
    Track un événement métier.
    
    Args:
        metric_counter: Compteur Prometheus
        **labels: Labels pour la métrique
    """
    try:
        metric_counter.labels(**labels).inc()
    except Exception as e:
        logger.warning(f"Erreur lors du tracking métrique: {str(e)}")


@asynccontextmanager
async def track_operation_duration(histogram, **labels):
    """
    Context manager pour tracker la durée d'une opération.
    
    Args:
        histogram: Histogramme Prometheus
        **labels: Labels pour la métrique
    """
    start_time = time.time()
    try:
        yield
    finally:
        duration = time.time() - start_time
        try:
            histogram.labels(**labels).observe(duration)
        except Exception as e:
            logger.warning(f"Erreur lors du tracking de durée: {str(e)}")


async def get_metrics_summary() -> Dict[str, Any]:
    """
    Récupère un résumé des métriques principales.
    
    Returns:
        Dictionnaire des métriques résumées
    """
    async with get_async_db() as db:
        return await metrics_collector.collect_business_metrics(db)


def get_prometheus_metrics() -> str:
    """
    Génère les métriques au format Prometheus.
    
    Returns:
        Métriques formatées pour Prometheus
    """
    return generate_latest(REGISTRY).decode('utf-8')


# Fonctions utilitaires pour les endpoints
def increment_evaluation_created(type_evaluation: str, ecole_id: int):
    """Incrémente le compteur d'évaluations créées."""
    track_business_event(
        EVALUATIONS_CREATED,
        type_evaluation=type_evaluation,
        ecole_id=str(ecole_id)
    )


def increment_note_created(ecole_id: int):
    """Incrémente le compteur de notes créées."""
    track_business_event(
        NOTES_CREATED,
        ecole_id=str(ecole_id)
    )


def increment_bulletin_generated(ecole_id: int, periode_id: int):
    """Incrémente le compteur de bulletins générés."""
    track_business_event(
        BULLETINS_GENERATED,
        ecole_id=str(ecole_id),
        periode_id=str(periode_id)
    )


def record_validation_duration(duration_hours: float, ecole_id: int):
    """Enregistre la durée de validation."""
    VALIDATION_DURATION.labels(ecole_id=str(ecole_id)).observe(duration_hours)


def update_average_grade(grade: float, ecole_id: int, periode_id: int):
    """Met à jour la note moyenne."""
    AVERAGE_GRADE.labels(
        ecole_id=str(ecole_id),
        periode_id=str(periode_id)
    ).set(grade)
