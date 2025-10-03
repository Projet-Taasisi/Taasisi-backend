"""
API endpoints pour les métriques et monitoring du service d'évaluation.

Ce module expose les métriques métier et de performance pour le monitoring
et les dashboards de supervision.
"""
import logging
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_async_db
from app.utils.auth import verify_token, admin_only
from app.utils.metrics import (
    get_metrics_summary,
    get_prometheus_metrics,
    metrics_collector
)
from app.utils.error_handlers import handle_errors, create_success_response

logger = logging.getLogger("evaluation-service.metrics")

router = APIRouter(prefix="/metrics", tags=["Métriques"])


@router.get("/summary", response_model=Dict[str, Any])
@handle_errors
async def get_business_metrics_summary(
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(admin_only)
):
    """
    Récupère un résumé des métriques métier principales.
    
    Accessible uniquement aux administrateurs.
    Fournit une vue d'ensemble des indicateurs clés de performance.
    """
    logger.info(f"Collecte des métriques demandée par l'utilisateur {token.get('user_id')}")
    
    metrics = await get_metrics_summary()
    
    return create_success_response(
        data=metrics,
        message="Métriques collectées avec succès"
    )


@router.get("/prometheus")
@handle_errors
async def get_prometheus_metrics_endpoint(
    token: dict = Depends(admin_only)
):
    """
    Expose les métriques au format Prometheus.
    
    Accessible uniquement aux administrateurs.
    Utilisé par les systèmes de monitoring comme Prometheus/Grafana.
    """
    logger.info(f"Métriques Prometheus demandées par l'utilisateur {token.get('user_id')}")
    
    metrics_data = get_prometheus_metrics()
    
    return Response(
        content=metrics_data,
        media_type="text/plain; version=0.0.4; charset=utf-8"
    )


@router.get("/health")
async def health_check():
    """
    Endpoint de vérification de santé du service.
    
    Accessible sans authentification.
    Utilisé par les load balancers et systèmes de monitoring.
    """
    try:
        # Vérifications de base
        health_status = {
            "status": "healthy",
            "service": "evaluation-service",
            "version": "1.0.0",
            "timestamp": metrics_collector.start_time
        }
        
        return create_success_response(
            data=health_status,
            message="Service en bonne santé"
        )
    
    except Exception as e:
        logger.error(f"Erreur lors du health check: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service indisponible"
        )


@router.get("/detailed", response_model=Dict[str, Any])
@handle_errors
async def get_detailed_metrics(
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(admin_only)
):
    """
    Récupère des métriques détaillées pour l'analyse approfondie.
    
    Accessible uniquement aux administrateurs.
    Fournit des données granulaires pour le diagnostic et l'optimisation.
    """
    logger.info(f"Métriques détaillées demandées par l'utilisateur {token.get('user_id')}")
    
    # Collecte des métriques de base
    base_metrics = await get_metrics_summary()
    
    # Métriques additionnelles détaillées
    detailed_metrics = {
        **base_metrics,
        "database_metrics": await _get_database_metrics(db),
        "cache_metrics": await _get_cache_metrics(),
        "system_metrics": _get_system_metrics()
    }
    
    return create_success_response(
        data=detailed_metrics,
        message="Métriques détaillées collectées avec succès"
    )


async def _get_database_metrics(db: AsyncSession) -> Dict[str, Any]:
    """Collecte les métriques de base de données."""
    try:
        # Simulation - à adapter selon le driver DB utilisé
        return {
            "active_connections": 0,  # À implémenter selon le pool de connexions
            "query_count": 0,         # À implémenter avec un compteur
            "avg_query_time": 0.0     # À implémenter avec des métriques
        }
    except Exception as e:
        logger.warning(f"Erreur lors de la collecte des métriques DB: {str(e)}")
        return {"error": "Métriques DB indisponibles"}


async def _get_cache_metrics() -> Dict[str, Any]:
    """Collecte les métriques de cache."""
    try:
        # Simulation - à adapter selon le système de cache utilisé
        return {
            "hit_rate": 0.85,         # À implémenter avec Redis/cache
            "miss_rate": 0.15,
            "total_keys": 0,
            "memory_usage": "0MB"
        }
    except Exception as e:
        logger.warning(f"Erreur lors de la collecte des métriques cache: {str(e)}")
        return {"error": "Métriques cache indisponibles"}


def _get_system_metrics() -> Dict[str, Any]:
    """Collecte les métriques système."""
    try:
        import psutil
        
        return {
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_usage": psutil.disk_usage('/').percent
        }
    except ImportError:
        return {"error": "psutil non disponible"}
    except Exception as e:
        logger.warning(f"Erreur lors de la collecte des métriques système: {str(e)}")
        return {"error": "Métriques système indisponibles"}


@router.post("/reset-counters")
@handle_errors
async def reset_metrics_counters(
    token: dict = Depends(admin_only)
):
    """
    Remet à zéro les compteurs de métriques.
    
    Accessible uniquement aux administrateurs.
    Utilisé pour les tests ou la maintenance.
    """
    logger.warning(f"Reset des compteurs demandé par l'utilisateur {token.get('user_id')}")
    
    try:
        # Reset des compteurs Prometheus
        from app.utils.metrics import REGISTRY
        REGISTRY._collector_to_names.clear()
        REGISTRY._names_to_collectors.clear()
        
        return create_success_response(
            message="Compteurs de métriques remis à zéro"
        )
    
    except Exception as e:
        logger.error(f"Erreur lors du reset des compteurs: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du reset des compteurs"
        )
