"""
Endpoints de monitoring pour evaluation-service
Expose les métriques de santé et performance
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Dict, Any

from app.db.database import get_async_db
from app.utils.monitoring import monitoring_service
from app.core.auth import get_current_user


router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/health/detailed")
async def get_detailed_health(
    db: AsyncSession = Depends(get_async_db)
) -> Dict[str, Any]:
    """
    Endpoint de santé détaillé avec métriques complètes
    """
    return await monitoring_service.get_comprehensive_health(db)


@router.get("/metrics/system")
async def get_system_metrics() -> Dict[str, Any]:
    """
    Métriques système (CPU, mémoire, disque)
    """
    return await monitoring_service.get_system_metrics()


@router.get("/metrics/business")
async def get_business_metrics(
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Métriques métier (évaluations, notes, bulletins)
    Nécessite une authentification
    """
    return await monitoring_service.get_business_metrics(db)


@router.get("/metrics/prometheus")
async def get_prometheus_metrics() -> str:
    """
    Métriques au format Prometheus
    """
    return monitoring_service.get_prometheus_metrics()


@router.get("/status")
async def get_service_status() -> Dict[str, Any]:
    """
    Statut simple du service
    """
    return {
        "service": "evaluation-service",
        "status": "running",
        "timestamp": monitoring_service.start_time.isoformat(),
        "version": "0.2.0"
    }
