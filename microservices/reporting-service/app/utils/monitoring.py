"""Module de monitoring Prometheus pour le service de rapports"""

import time
import logging
from typing import Dict, Any, Optional
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    Info,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from functools import wraps
import asyncio
from datetime import datetime

from app.core.config import settings

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# =============================================================================
# MÉTRIQUES OPÉRATIONNELLES
# =============================================================================

# Compteurs de requêtes HTTP
http_requests_total = Counter(
    "reporting_http_requests_total",
    "Total des requêtes HTTP",
    ["method", "endpoint", "status_code"],
)

# Histogramme des temps de réponse
http_request_duration_seconds = Histogram(
    "reporting_http_request_duration_seconds",
    "Durée des requêtes HTTP en secondes",
    ["method", "endpoint"],
)

# Compteur d'erreurs
http_errors_total = Counter(
    "reporting_http_errors_total", "Total des erreurs HTTP", ["endpoint", "error_type"]
)

# =============================================================================
# MÉTRIQUES MÉTIER - RAPPORTS
# =============================================================================

# Compteur de rapports générés
reports_generated_total = Counter(
    "reporting_reports_generated_total",
    "Total des rapports générés",
    ["report_type", "status", "ecole_id"],
)

# Histogramme du temps de génération des rapports
report_generation_duration_seconds = Histogram(
    "reporting_report_generation_duration_seconds",
    "Durée de génération des rapports en secondes",
    ["report_type"],
)

# Jauge des rapports en cours de traitement
reports_processing_current = Gauge(
    "reporting_reports_processing_current",
    "Nombre de rapports en cours de traitement",
    ["report_type"],
)

# Compteur d'exports de rapports
report_exports_total = Counter(
    "reporting_report_exports_total",
    "Total des exports de rapports",
    ["format", "report_type"],
)

# =============================================================================
# MÉTRIQUES MÉTIER - DASHBOARDS
# =============================================================================

# Compteur de dashboards consultés
dashboards_viewed_total = Counter(
    "reporting_dashboards_viewed_total",
    "Total des consultations de dashboards",
    ["user_role", "ecole_id"],
)

# Histogramme du temps de chargement des dashboards
dashboard_load_duration_seconds = Histogram(
    "reporting_dashboard_load_duration_seconds",
    "Durée de chargement des dashboards en secondes",
    ["user_role"],
)

# =============================================================================
# MÉTRIQUES CACHE REDIS
# =============================================================================

# Compteur de hits/miss du cache
cache_operations_total = Counter(
    "reporting_cache_operations_total",
    "Total des opérations de cache",
    [
        "operation",
        "result",
    ],  # operation: get/set/delete, result: hit/miss/success/error
)

# Histogramme des temps d'opération cache
cache_operation_duration_seconds = Histogram(
    "reporting_cache_operation_duration_seconds",
    "Durée des opérations de cache en secondes",
    ["operation"],
)

# Jauge de la taille du cache
cache_size_bytes = Gauge("reporting_cache_size_bytes", "Taille du cache Redis en bytes")

# =============================================================================
# MÉTRIQUES SYSTÈME
# =============================================================================

# Informations sur le service
service_info = Info("reporting_service_info", "Informations sur le service de rapports")

# Jauge du nombre de connexions actives
active_connections = Gauge(
    "reporting_active_connections", "Nombre de connexions actives"
)

# Jauge de l'utilisation mémoire
memory_usage_bytes = Gauge(
    "reporting_memory_usage_bytes", "Utilisation mémoire en bytes"
)

# =============================================================================
# MÉTRIQUES RÉSEAU
# =============================================================================

# Jauge du trafic réseau entrant
network_receive_bytes_total = Gauge(
    "reporting_network_receive_bytes_total", "Total des octets reçus sur le réseau"
)

# Jauge du trafic réseau sortant
network_transmit_bytes_total = Gauge(
    "reporting_network_transmit_bytes_total", "Total des octets envoyés sur le réseau"
)

# Jauge de la latence réseau (estimée)
network_latency_ms = Gauge(
    "reporting_network_latency_ms", "Latence réseau moyenne en millisecondes"
)

# Jauges de débit (MB/s)
network_receive_mbps = Gauge(
    "reporting_network_receive_mbps", "Débit réseau entrant en MB/s"
)

network_transmit_mbps = Gauge(
    "reporting_network_transmit_mbps", "Débit réseau sortant en MB/s"
)

# =============================================================================
# MÉTRIQUES BASE DE DONNÉES
# =============================================================================

# Jauge des connexions à la base de données
db_connections_active = Gauge(
    "reporting_db_connections_active",
    "Nombre de connexions actives à la base de données",
)

db_pool_size = Gauge(
    "reporting_db_pool_size", "Taille du pool de connexions à la base de données"
)

db_checkedout_connections = Gauge(
    "reporting_db_checkedout_connections", "Nombre de connexions DB utilisées"
)

# =============================================================================
# DÉCORATEURS DE MONITORING
# =============================================================================


def monitor_endpoint(endpoint_name: str):
    """Décorateur pour monitorer les endpoints"""

    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()
            method = "GET"  # Par défaut, peut être amélioré
            status_code = "200"

            try:
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                status_code = "500"
                http_errors_total.labels(
                    endpoint=endpoint_name, error_type=type(e).__name__
                ).inc()
                raise
            finally:
                duration = time.time() - start_time
                http_requests_total.labels(
                    method=method, endpoint=endpoint_name, status_code=status_code
                ).inc()
                http_request_duration_seconds.labels(
                    method=method, endpoint=endpoint_name
                ).observe(duration)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start_time = time.time()
            method = "GET"
            status_code = "200"

            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                status_code = "500"
                http_errors_total.labels(
                    endpoint=endpoint_name, error_type=type(e).__name__
                ).inc()
                raise
            finally:
                duration = time.time() - start_time
                http_requests_total.labels(
                    method=method, endpoint=endpoint_name, status_code=status_code
                ).inc()
                http_request_duration_seconds.labels(
                    method=method, endpoint=endpoint_name
                ).observe(duration)

        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper

    return decorator


def monitor_report_generation(report_type: str):
    """Décorateur pour monitorer la génération de rapports"""

    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()
            reports_processing_current.labels(report_type=report_type).inc()

            try:
                result = await func(*args, **kwargs)
                reports_generated_total.labels(
                    report_type=report_type,
                    status="success",
                    ecole_id=kwargs.get("ecole_id", "unknown"),
                ).inc()
                return result
            except Exception as e:
                reports_generated_total.labels(
                    report_type=report_type,
                    status="error",
                    ecole_id=kwargs.get("ecole_id", "unknown"),
                ).inc()
                logger.error(f"Erreur génération rapport {report_type}: {str(e)}")
                raise
            finally:
                duration = time.time() - start_time
                report_generation_duration_seconds.labels(
                    report_type=report_type
                ).observe(duration)
                reports_processing_current.labels(report_type=report_type).dec()

        return async_wrapper if asyncio.iscoroutinefunction(func) else func

    return decorator


def monitor_cache_operation(operation: str):
    """Décorateur pour monitorer les opérations de cache"""

    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()

            try:
                result = await func(*args, **kwargs)
                # Déterminer si c'est un hit ou miss pour les opérations get
                if operation == "get":
                    cache_result = "hit" if result is not None else "miss"
                else:
                    cache_result = "success"

                cache_operations_total.labels(
                    operation=operation, result=cache_result
                ).inc()
                return result
            except Exception as e:
                cache_operations_total.labels(operation=operation, result="error").inc()
                raise
            finally:
                duration = time.time() - start_time
                cache_operation_duration_seconds.labels(operation=operation).observe(
                    duration
                )

        return async_wrapper if asyncio.iscoroutinefunction(func) else func

    return decorator


# =============================================================================
# GESTION DES DÉBITS (MB/s)
# =============================================================================


class ThroughputTracker:
    def __init__(self):
        self.last_recv = 0
        self.last_sent = 0
        self.last_time = time.time()

    def update(self, current_recv: int, current_sent: int) -> Dict[str, float]:
        now = time.time()
        elapsed = now - self.last_time

        if elapsed < 0.1:  # Trop court pour un calcul précis
            return {"recv_mbps": 0.0, "sent_mbps": 0.0}

        recv_delta = current_recv - self.last_recv
        sent_delta = current_sent - self.last_sent

        # Conversion Bytes -> Megabytes
        recv_mb = recv_delta / (1024 * 1024)
        sent_mb = sent_delta / (1024 * 1024)

        # Débit en MB/s
        recv_mbps = recv_mb / elapsed
        sent_mbps = sent_mb / elapsed

        self.last_recv = current_recv
        self.last_sent = current_sent
        self.last_time = now

        # Mise à jour des jauges
        network_receive_mbps.set(recv_mbps)
        network_transmit_mbps.set(sent_mbps)

        return {"recv_mbps": round(recv_mbps, 4), "sent_mbps": round(sent_mbps, 4)}


# Instance globale pour le suivi
throughput_tracker = ThroughputTracker()

# =============================================================================
# FONCTIONS UTILITAIRES
# =============================================================================


def init_service_info():
    """Initialise les informations du service"""
    service_info.info(
        {
            "service_name": settings.SERVICE_NAME,
            "version": settings.VERSION,
            "description": settings.DESCRIPTION,
            "start_time": datetime.now().isoformat(),
        }
    )


def record_dashboard_view(user_role: str, ecole_id: str):
    """Enregistre une consultation de dashboard"""
    dashboards_viewed_total.labels(user_role=user_role, ecole_id=ecole_id).inc()


def record_report_export(format_type: str, report_type: str):
    """Enregistre un export de rapport"""
    report_exports_total.labels(format=format_type, report_type=report_type).inc()


def update_active_connections(count: int):
    """Met à jour le nombre de connexions actives"""
    active_connections.set(count)


def update_memory_usage(bytes_used: int):
    """Met à jour l'utilisation mémoire"""
    memory_usage_bytes.set(bytes_used)


def update_cache_size(size_bytes: int):
    """Met à jour la taille du cache"""
    cache_size_bytes.set(size_bytes)


def update_network_metrics(receiving: int, transmitting: int):
    """Met à jour les métriques réseau"""
    network_receive_bytes_total.set(receiving)
    network_transmit_bytes_total.set(transmitting)


def update_db_metrics(active: int, pool: int, checkedout: int):
    """Met à jour les métriques de base de données"""
    db_connections_active.set(active)
    db_pool_size.set(pool)
    db_checkedout_connections.set(checkedout)


def get_prometheus_metrics() -> str:
    """Retourne les métriques au format Prometheus"""
    return generate_latest()


def get_metrics_content_type() -> str:
    """Retourne le content-type pour les métriques Prometheus"""
    return CONTENT_TYPE_LATEST


# =============================================================================
# MÉTRIQUES MÉTIER SPÉCIALISÉES
# =============================================================================


def get_metric_value(metric) -> float:
    """Extraire la valeur d'une métrique Prometheus de manière sécurisée"""
    try:
        # Pour les métriques sans labels
        if not hasattr(metric, "_labelnames") or not metric._labelnames:
            return metric._value.get()
        # Pour les métriques avec labels
        return sum(child._value.get() for child in metric._metrics.values())
    except Exception as e:
        # Fallback si l'implémentation interne change
        try:
            return sum(sample.value for sample in metric.collect()[0].samples)
        except:
            return 0.0


def get_business_metrics() -> Dict[str, Any]:
    """Retourne les métriques métier sous forme de dictionnaire"""
    # Calcul de l'uptime
    uptime = 0.0
    try:
        # Extraire le start_time des infos de service
        samples = list(service_info.collect()[0].samples)
        for s in samples:
            if s.name == "reporting_service_info" and "start_time" in s.labels:
                start_dt = datetime.fromisoformat(s.labels["start_time"])
                uptime = (datetime.now() - start_dt).total_seconds()
                break
    except:
        pass

    return {
        "reports": {
            "total_generated": get_metric_value(reports_generated_total),
            "currently_processing": get_metric_value(reports_processing_current),
            "total_exports": get_metric_value(report_exports_total),
        },
        "dashboards": {
            "total_views": get_metric_value(dashboards_viewed_total),
        },
        "cache": {
            "total_operations": get_metric_value(cache_operations_total),
            "current_size_bytes": get_metric_value(cache_size_bytes),
        },
        "system": {
            "active_connections": get_metric_value(active_connections),
            "memory_usage_bytes": get_metric_value(memory_usage_bytes),
            "network": {
                "incoming": get_metric_value(network_receive_bytes_total),
                "outgoing": get_metric_value(network_transmit_bytes_total),
                "incoming_mbps": get_metric_value(network_receive_mbps),
                "outgoing_mbps": get_metric_value(network_transmit_mbps),
                "latency": get_metric_value(network_latency_ms),
            },
        },
        "database": {
            "active_connections": get_metric_value(db_connections_active),
            "pool_size": get_metric_value(db_pool_size),
            "checkedout": get_metric_value(db_checkedout_connections),
        },
        "service_info": {
            "name": settings.SERVICE_NAME,
            "version": settings.VERSION,
            "uptime_seconds": uptime,
        },
    }


def get_health_status() -> Dict[str, Any]:
    """Retourne le statut de santé du service"""
    try:
        # Vérifications de santé basiques
        current_time = datetime.now()

        # Vérifier si le service répond
        service_healthy = True

        # Vérifier les métriques critiques
        total_req = get_metric_value(http_requests_total)
        total_err = get_metric_value(http_errors_total)
        error_rate = total_err / max(total_req, 1)
        high_error_rate = error_rate > 0.1  # Plus de 10% d'erreurs

        # Statut global
        overall_status = (
            "healthy" if service_healthy and not high_error_rate else "unhealthy"
        )

        return {
            "status": overall_status,
            "timestamp": current_time.isoformat(),
            "service": settings.SERVICE_NAME,
            "version": settings.VERSION,
            "checks": {
                "service_responsive": service_healthy,
                "error_rate_acceptable": not high_error_rate,
                "error_rate": round(error_rate * 100, 2),
            },
            "metrics_summary": {
                "total_requests": total_req,
                "total_errors": total_err,
                "reports_generated": get_metric_value(reports_generated_total),
                "cache_operations": get_metric_value(cache_operations_total),
            },
        }
    except Exception as e:
        logger.error(f"Erreur lors de la vérification de santé: {str(e)}")
        return {
            "status": "unhealthy",
            "timestamp": datetime.now().isoformat(),
            "error": str(e),
        }


# Initialiser les informations du service au chargement du module
init_service_info()
