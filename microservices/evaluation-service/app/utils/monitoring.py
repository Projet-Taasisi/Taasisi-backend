"""
Système de monitoring avancé pour evaluation-service
Collecte des métriques de performance, santé et business
"""
import time
import logging
import psutil
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.utils.cache import get_redis


# Métriques Prometheus
REGISTRY = CollectorRegistry()

# Compteurs
REQUEST_COUNT = Counter(
    'evaluation_requests_total',
    'Total des requêtes par endpoint',
    ['method', 'endpoint', 'status_code'],
    registry=REGISTRY
)

ERROR_COUNT = Counter(
    'evaluation_errors_total',
    'Total des erreurs par type',
    ['error_type', 'endpoint'],
    registry=REGISTRY
)

# Histogrammes pour les temps de réponse
REQUEST_DURATION = Histogram(
    'evaluation_request_duration_seconds',
    'Durée des requêtes en secondes',
    ['method', 'endpoint'],
    registry=REGISTRY
)

# Jauges pour les métriques système
ACTIVE_CONNECTIONS = Gauge(
    'evaluation_active_connections',
    'Connexions actives à la base de données',
    registry=REGISTRY
)

MEMORY_USAGE = Gauge(
    'evaluation_memory_usage_bytes',
    'Utilisation mémoire en bytes',
    registry=REGISTRY
)

CPU_USAGE = Gauge(
    'evaluation_cpu_usage_percent',
    'Utilisation CPU en pourcentage',
    registry=REGISTRY
)

REDIS_CONNECTIONS = Gauge(
    'evaluation_redis_connections',
    'Connexions Redis actives',
    registry=REGISTRY
)

# Métriques métier
EVALUATIONS_CREATED = Counter(
    'evaluation_evaluations_created_total',
    'Total des évaluations créées',
    ['type_evaluation'],
    registry=REGISTRY
)

NOTES_CREATED = Counter(
    'evaluation_notes_created_total',
    'Total des notes créées',
    registry=REGISTRY
)

BULLETINS_GENERATED = Counter(
    'evaluation_bulletins_generated_total',
    'Total des bulletins générés',
    registry=REGISTRY
)


@dataclass
class HealthStatus:
    """Statut de santé d'un composant"""
    status: str  # healthy, degraded, unhealthy
    details: Optional[str] = None
    response_time: Optional[float] = None
    last_check: Optional[datetime] = None


class MonitoringService:
    """Service de monitoring centralisé"""
    
    def __init__(self):
        self.logger = logging.getLogger("evaluation-service.monitoring")
        self.start_time = datetime.now()
        self._health_cache = {}
        self._cache_ttl = 30  # 30 secondes
    
    async def get_system_metrics(self) -> Dict[str, Any]:
        """Collecte les métriques système"""
        try:
            # Métriques CPU et mémoire
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            # Mettre à jour les jauges Prometheus
            CPU_USAGE.set(cpu_percent)
            MEMORY_USAGE.set(memory.used)
            
            return {
                "cpu": {
                    "usage_percent": cpu_percent,
                    "count": psutil.cpu_count()
                },
                "memory": {
                    "total": memory.total,
                    "used": memory.used,
                    "available": memory.available,
                    "percent": memory.percent
                },
                "disk": {
                    "total": disk.total,
                    "used": disk.used,
                    "free": disk.free,
                    "percent": disk.percent
                },
                "uptime": str(datetime.now() - self.start_time)
            }
        except Exception as e:
            self.logger.error(f"Erreur collecte métriques système: {e}")
            return {}
    
    async def check_database_health(self, db: AsyncSession) -> HealthStatus:
        """Vérifie la santé de la base de données"""
        cache_key = "db_health"
        
        # Vérifier le cache
        if cache_key in self._health_cache:
            cached = self._health_cache[cache_key]
            if datetime.now() - cached.last_check < timedelta(seconds=self._cache_ttl):
                return cached
        
        try:
            start_time = time.time()
            result = await db.execute(text("SELECT 1"))
            response_time = time.time() - start_time
            
            status = HealthStatus(
                status="healthy",
                details="Connexion base de données OK",
                response_time=response_time,
                last_check=datetime.now()
            )
            
            # Mettre à jour les métriques
            ACTIVE_CONNECTIONS.set(1)  # Simplifié pour l'exemple
            
        except Exception as e:
            status = HealthStatus(
                status="unhealthy",
                details=f"Erreur base de données: {str(e)}",
                last_check=datetime.now()
            )
            self.logger.error(f"Database health check failed: {e}")
        
        # Mettre en cache
        self._health_cache[cache_key] = status
        return status
    
    async def check_redis_health(self) -> HealthStatus:
        """Vérifie la santé de Redis"""
        cache_key = "redis_health"
        
        if cache_key in self._health_cache:
            cached = self._health_cache[cache_key]
            if datetime.now() - cached.last_check < timedelta(seconds=self._cache_ttl):
                return cached
        
        try:
            redis_client = await get_redis()
            if redis_client is None:
                status = HealthStatus(
                    status="degraded",
                    details="Redis désactivé",
                    last_check=datetime.now()
                )
            else:
                start_time = time.time()
                await redis_client.ping()
                response_time = time.time() - start_time
                
                status = HealthStatus(
                    status="healthy",
                    details="Redis connexion OK",
                    response_time=response_time,
                    last_check=datetime.now()
                )
                
                # Métriques Redis
                REDIS_CONNECTIONS.set(1)
                
        except Exception as e:
            status = HealthStatus(
                status="unhealthy",
                details=f"Erreur Redis: {str(e)}",
                last_check=datetime.now()
            )
            self.logger.error(f"Redis health check failed: {e}")
        
        self._health_cache[cache_key] = status
        return status
    
    async def get_business_metrics(self, db: AsyncSession) -> Dict[str, Any]:
        """Collecte les métriques métier"""
        try:
            # Requêtes pour les statistiques métier
            queries = {
                "evaluations_today": """
                    SELECT COUNT(*) FROM evaluations 
                    WHERE DATE(created_at) = CURRENT_DATE
                """,
                "notes_today": """
                    SELECT COUNT(*) FROM notes 
                    WHERE DATE(created_at) = CURRENT_DATE
                """,
                "bulletins_this_month": """
                    SELECT COUNT(*) FROM bulletins 
                    WHERE EXTRACT(MONTH FROM created_at) = EXTRACT(MONTH FROM CURRENT_DATE)
                    AND EXTRACT(YEAR FROM created_at) = EXTRACT(YEAR FROM CURRENT_DATE)
                """
            }
            
            metrics = {}
            for key, query in queries.items():
                try:
                    result = await db.execute(text(query))
                    count = result.scalar() or 0
                    metrics[key] = count
                except Exception as e:
                    self.logger.warning(f"Erreur métrique {key}: {e}")
                    metrics[key] = 0
            
            return metrics
            
        except Exception as e:
            self.logger.error(f"Erreur collecte métriques métier: {e}")
            return {}
    
    async def get_comprehensive_health(self, db: AsyncSession) -> Dict[str, Any]:
        """Rapport de santé complet du service"""
        try:
            # Collecter toutes les métriques
            system_metrics = await self.get_system_metrics()
            db_health = await self.check_database_health(db)
            redis_health = await self.check_redis_health()
            business_metrics = await self.get_business_metrics(db)
            
            # Déterminer le statut global
            overall_status = "healthy"
            if db_health.status == "unhealthy":
                overall_status = "unhealthy"
            elif db_health.status == "degraded" or redis_health.status == "degraded":
                overall_status = "degraded"
            
            return {
                "timestamp": datetime.now().isoformat(),
                "overall_status": overall_status,
                "uptime": str(datetime.now() - self.start_time),
                "components": {
                    "database": {
                        "status": db_health.status,
                        "details": db_health.details,
                        "response_time": db_health.response_time
                    },
                    "redis": {
                        "status": redis_health.status,
                        "details": redis_health.details,
                        "response_time": redis_health.response_time
                    }
                },
                "system": system_metrics,
                "business": business_metrics,
                "version": "0.2.0",
                "environment": "development"
            }
            
        except Exception as e:
            self.logger.error(f"Erreur rapport santé complet: {e}")
            return {
                "timestamp": datetime.now().isoformat(),
                "overall_status": "unhealthy",
                "error": str(e)
            }
    
    def record_request(self, method: str, endpoint: str, status_code: int, duration: float):
        """Enregistre une requête dans les métriques"""
        REQUEST_COUNT.labels(method=method, endpoint=endpoint, status_code=status_code).inc()
        REQUEST_DURATION.labels(method=method, endpoint=endpoint).observe(duration)
    
    def record_error(self, error_type: str, endpoint: str):
        """Enregistre une erreur dans les métriques"""
        ERROR_COUNT.labels(error_type=error_type, endpoint=endpoint).inc()
    
    def record_business_event(self, event_type: str, **kwargs):
        """Enregistre un événement métier"""
        if event_type == "evaluation_created":
            type_eval = kwargs.get("type_evaluation", "unknown")
            EVALUATIONS_CREATED.labels(type_evaluation=type_eval).inc()
        elif event_type == "note_created":
            NOTES_CREATED.inc()
        elif event_type == "bulletin_generated":
            BULLETINS_GENERATED.inc()
    
    def get_prometheus_metrics(self) -> str:
        """Retourne les métriques au format Prometheus"""
        return generate_latest(REGISTRY).decode('utf-8')


# Instance globale du service de monitoring
monitoring_service = MonitoringService()
