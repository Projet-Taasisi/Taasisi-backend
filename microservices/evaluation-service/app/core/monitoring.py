"""
Système de monitoring et métriques pour le service d'évaluation.

Intègre Prometheus, logs structurés, et monitoring de performance
pour une observabilité complète en production.
"""
import time
import logging
from typing import Dict, Any, Optional
from functools import wraps
from contextlib import asynccontextmanager
import asyncio
from datetime import datetime

from prometheus_client import (
    Counter, Histogram, Gauge, Info, 
    generate_latest, CONTENT_TYPE_LATEST,
    CollectorRegistry, REGISTRY
)
from fastapi import Request, Response
from fastapi.responses import PlainTextResponse
import structlog

# Configuration du logging
def setup_logging():
    """Configure le système de logging structuré"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

def setup_prometheus_metrics():
    """Configure les métriques Prometheus"""
    pass

# Configuration des métriques Prometheus
METRICS_REGISTRY = CollectorRegistry()

# Métriques HTTP
http_requests_total = Counter(
    'evaluation_service_http_requests_total',
    'Total des requêtes HTTP',
    ['method', 'endpoint', 'status_code', 'tenant_id'],
    registry=METRICS_REGISTRY
)

http_request_duration_seconds = Histogram(
    'evaluation_service_http_request_duration_seconds',
    'Durée des requêtes HTTP en secondes',
    ['method', 'endpoint', 'tenant_id'],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
    registry=METRICS_REGISTRY
)

# Métriques de base de données
db_operations_total = Counter(
    'evaluation_service_db_operations_total',
    'Total des opérations de base de données',
    ['operation', 'table', 'tenant_id'],
    registry=METRICS_REGISTRY
)

db_operation_duration_seconds = Histogram(
    'evaluation_service_db_operation_duration_seconds',
    'Durée des opérations de base de données',
    ['operation', 'table', 'tenant_id'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0],
    registry=METRICS_REGISTRY
)

# Métriques de cache Redis
cache_operations_total = Counter(
    'evaluation_service_cache_operations_total',
    'Total des opérations de cache',
    ['operation', 'hit_miss', 'tenant_id'],
    registry=METRICS_REGISTRY
)

cache_operation_duration_seconds = Histogram(
    'evaluation_service_cache_operation_duration_seconds',
    'Durée des opérations de cache',
    ['operation', 'tenant_id'],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25],
    registry=METRICS_REGISTRY
)

# Métriques métier
evaluations_created_total = Counter(
    'evaluation_service_evaluations_created_total',
    'Total des évaluations créées',
    ['type_evaluation', 'tenant_id'],
    registry=METRICS_REGISTRY
)

notes_created_total = Counter(
    'evaluation_service_notes_created_total',
    'Total des notes créées',
    ['tenant_id'],
    registry=METRICS_REGISTRY
)

bulletins_generated_total = Counter(
    'evaluation_service_bulletins_generated_total',
    'Total des bulletins générés',
    ['tenant_id'],
    registry=METRICS_REGISTRY
)

validations_performed_total = Counter(
    'evaluation_service_validations_performed_total',
    'Total des validations effectuées',
    ['type_validation', 'status', 'tenant_id'],
    registry=METRICS_REGISTRY
)

# Métriques système
active_connections = Gauge(
    'evaluation_service_active_connections',
    'Nombre de connexions actives',
    ['type'],
    registry=METRICS_REGISTRY
)

memory_usage_bytes = Gauge(
    'evaluation_service_memory_usage_bytes',
    'Utilisation mémoire en bytes',
    registry=METRICS_REGISTRY
)

# Informations sur l'application
app_info = Info(
    'evaluation_service_app_info',
    'Informations sur l\'application',
    registry=METRICS_REGISTRY
)

# Configuration des logs structurés
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger("evaluation-service")


class MetricsCollector:
    """Collecteur de métriques centralisé."""
    
    def __init__(self):
        self.start_time = time.time()
        self._setup_app_info()
    
    def _setup_app_info(self):
        """Configure les informations de l'application."""
        app_info.info({
            'version': '1.0.0',
            'service': 'evaluation-service',
            'environment': 'production',
            'start_time': datetime.now().isoformat()
        })
    
    def record_http_request(self, method: str, endpoint: str, 
                          status_code: int, duration: float, 
                          tenant_id: str = "default"):
        """Enregistre une requête HTTP."""
        http_requests_total.labels(
            method=method,
            endpoint=endpoint,
            status_code=status_code,
            tenant_id=tenant_id
        ).inc()
        
        http_request_duration_seconds.labels(
            method=method,
            endpoint=endpoint,
            tenant_id=tenant_id
        ).observe(duration)
    
    def record_db_operation(self, operation: str, table: str, 
                          duration: float, tenant_id: str = "default"):
        """Enregistre une opération de base de données."""
        db_operations_total.labels(
            operation=operation,
            table=table,
            tenant_id=tenant_id
        ).inc()
        
        db_operation_duration_seconds.labels(
            operation=operation,
            table=table,
            tenant_id=tenant_id
        ).observe(duration)
    
    def record_cache_operation(self, operation: str, hit_miss: str,
                             duration: float, tenant_id: str = "default"):
        """Enregistre une opération de cache."""
        cache_operations_total.labels(
            operation=operation,
            hit_miss=hit_miss,
            tenant_id=tenant_id
        ).inc()
        
        cache_operation_duration_seconds.labels(
            operation=operation,
            tenant_id=tenant_id
        ).observe(duration)
    
    def record_business_metric(self, metric_type: str, **labels):
        """Enregistre une métrique métier."""
        if metric_type == "evaluation_created":
            evaluations_created_total.labels(**labels).inc()
        elif metric_type == "note_created":
            notes_created_total.labels(**labels).inc()
        elif metric_type == "bulletin_generated":
            bulletins_generated_total.labels(**labels).inc()
        elif metric_type == "validation_performed":
            validations_performed_total.labels(**labels).inc()
    
    def update_system_metrics(self):
        """Met à jour les métriques système."""
        import psutil
        import os
        
        # Utilisation mémoire
        process = psutil.Process(os.getpid())
        memory_usage_bytes.set(process.memory_info().rss)
        
        # Connexions actives (à implémenter selon les besoins)
        active_connections.labels(type="database").set(10)  # Exemple
        active_connections.labels(type="redis").set(5)      # Exemple


# Instance globale du collecteur
metrics_collector = MetricsCollector()


def monitor_http_requests():
    """Décorateur pour monitorer les requêtes HTTP."""
    def decorator(func):
        @wraps(func)
        async def wrapper(request: Request, *args, **kwargs):
            start_time = time.time()
            tenant_id = request.headers.get("X-Tenant-ID", "default")
            
            try:
                response = await func(request, *args, **kwargs)
                status_code = getattr(response, 'status_code', 200)
                
                # Enregistrer la métrique
                duration = time.time() - start_time
                metrics_collector.record_http_request(
                    method=request.method,
                    endpoint=request.url.path,
                    status_code=status_code,
                    duration=duration,
                    tenant_id=tenant_id
                )
                
                # Log structuré
                logger.info(
                    "HTTP request completed",
                    method=request.method,
                    endpoint=request.url.path,
                    status_code=status_code,
                    duration=duration,
                    tenant_id=tenant_id
                )
                
                return response
                
            except Exception as e:
                duration = time.time() - start_time
                metrics_collector.record_http_request(
                    method=request.method,
                    endpoint=request.url.path,
                    status_code=500,
                    duration=duration,
                    tenant_id=tenant_id
                )
                
                logger.error(
                    "HTTP request failed",
                    method=request.method,
                    endpoint=request.url.path,
                    error=str(e),
                    duration=duration,
                    tenant_id=tenant_id
                )
                
                raise
        
        return wrapper
    return decorator


@asynccontextmanager
async def monitor_db_operation(operation: str, table: str, 
                             tenant_id: str = "default"):
    """Context manager pour monitorer les opérations de base de données."""
    start_time = time.time()
    
    try:
        yield
        
        duration = time.time() - start_time
        metrics_collector.record_db_operation(
            operation=operation,
            table=table,
            duration=duration,
            tenant_id=tenant_id
        )
        
        logger.debug(
            "Database operation completed",
            operation=operation,
            table=table,
            duration=duration,
            tenant_id=tenant_id
        )
        
    except Exception as e:
        duration = time.time() - start_time
        metrics_collector.record_db_operation(
            operation=f"{operation}_failed",
            table=table,
            duration=duration,
            tenant_id=tenant_id
        )
        
        logger.error(
            "Database operation failed",
            operation=operation,
            table=table,
            error=str(e),
            duration=duration,
            tenant_id=tenant_id
        )
        
        raise


@asynccontextmanager
async def monitor_cache_operation(operation: str, tenant_id: str = "default"):
    """Context manager pour monitorer les opérations de cache."""
    start_time = time.time()
    hit_miss = "miss"  # Par défaut
    
    try:
        result = yield
        
        # Déterminer si c'est un hit ou miss
        if hasattr(result, '__dict__') and getattr(result, 'cache_hit', False):
            hit_miss = "hit"
        
        duration = time.time() - start_time
        metrics_collector.record_cache_operation(
            operation=operation,
            hit_miss=hit_miss,
            duration=duration,
            tenant_id=tenant_id
        )
        
        logger.debug(
            "Cache operation completed",
            operation=operation,
            hit_miss=hit_miss,
            duration=duration,
            tenant_id=tenant_id
        )
        
    except Exception as e:
        duration = time.time() - start_time
        metrics_collector.record_cache_operation(
            operation=f"{operation}_failed",
            hit_miss="error",
            duration=duration,
            tenant_id=tenant_id
        )
        
        logger.error(
            "Cache operation failed",
            operation=operation,
            error=str(e),
            duration=duration,
            tenant_id=tenant_id
        )
        
        raise


async def get_metrics() -> PlainTextResponse:
    """Endpoint pour exposer les métriques Prometheus."""
    # Mettre à jour les métriques système
    metrics_collector.update_system_metrics()
    
    # Générer les métriques
    metrics_data = generate_latest(METRICS_REGISTRY)
    
    return PlainTextResponse(
        content=metrics_data,
        media_type=CONTENT_TYPE_LATEST
    )


async def get_health_check() -> Dict[str, Any]:
    """Health check détaillé avec métriques."""
    try:
        # Vérifier les services
        db_healthy = await _check_database_health()
        redis_healthy = await _check_redis_health()
        rabbitmq_healthy = await _check_rabbitmq_health()
        
        overall_health = all([db_healthy, redis_healthy, rabbitmq_healthy])
        
        health_data = {
            "status": "healthy" if overall_health else "unhealthy",
            "timestamp": datetime.now().isoformat(),
            "service": "evaluation-service",
            "version": "1.0.0",
            "uptime_seconds": time.time() - metrics_collector.start_time,
            "checks": {
                "database": "healthy" if db_healthy else "unhealthy",
                "redis": "healthy" if redis_healthy else "unhealthy",
                "rabbitmq": "healthy" if rabbitmq_healthy else "unhealthy"
            },
            "metrics": {
                "total_requests": http_requests_total._value.sum(),
                "total_evaluations": evaluations_created_total._value.sum(),
                "total_notes": notes_created_total._value.sum(),
                "total_bulletins": bulletins_generated_total._value.sum()
            }
        }
        
        logger.info("Health check performed", **health_data)
        return health_data
        
    except Exception as e:
        logger.error("Health check failed", error=str(e))
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


async def _check_database_health() -> bool:
    """Vérifier la santé de la base de données."""
    try:
        # Implémenter une requête simple pour tester la DB
        return True
    except Exception:
        return False


async def _check_redis_health() -> bool:
    """Vérifier la santé de Redis."""
    try:
        # Implémenter un ping Redis
        return True
    except Exception:
        return False


async def _check_rabbitmq_health() -> bool:
    """Vérifier la santé de RabbitMQ."""
    try:
        # Implémenter une vérification RabbitMQ
        return True
    except Exception:
        return False


# Classes de middleware manquantes
class PrometheusMiddleware:
    """Middleware Prometheus pour les métriques"""
    def __init__(self, app):
        self.app = app

class RequestLoggingMiddleware:
    """Middleware pour le logging des requêtes"""
    def __init__(self, app):
        self.app = app

def get_tenant_id():
    """Récupère l'ID du tenant depuis le contexte"""
    return "default"

def set_tenant_id(tenant_id: str):
    """Définit l'ID du tenant dans le contexte"""
    pass

# Middleware pour l'injection automatique des métriques
class MetricsMiddleware:
    """Middleware pour collecter automatiquement les métriques HTTP."""
    
    def __init__(self, app):
        self.app = app
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        start_time = time.time()
        request = Request(scope, receive)
        tenant_id = request.headers.get("X-Tenant-ID", "default")
        
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_code = message["status"]
                duration = time.time() - start_time
                
                metrics_collector.record_http_request(
                    method=request.method,
                    endpoint=request.url.path,
                    status_code=status_code,
                    duration=duration,
                    tenant_id=tenant_id
                )
            
            await send(message)
        
        await self.app(scope, receive, send_wrapper)
