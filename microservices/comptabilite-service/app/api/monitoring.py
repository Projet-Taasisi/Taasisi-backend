"""
API pour le monitoring et les métriques du service de comptabilité
"""
from fastapi import APIRouter, Depends, Response, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func, and_
from typing import Dict, Any
from datetime import datetime, timedelta

from ..db.database import get_async_session
from ..models.comptabilite import (
    FactureEleve, Paiement, StatutPaiement, MethodePaiement
)
from ..utils.auth import get_tenant_id, is_comptable
from ..utils.monitoring import (
    get_prometheus_metrics,
    get_metrics_content_type,
    get_business_metrics,
    update_factures_gauges
)
from ..utils.cache import get_cache_stats

router = APIRouter()

@router.get("/health")
async def health_check():
    """
    Health check pour les load balancers et monitoring
    """
    return {
        "status": "healthy",
        "service": "comptabilite-service",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0"
    }

@router.get("/metrics/prometheus")
async def prometheus_metrics():
    """
    Endpoint pour les métriques Prometheus
    """
    metrics_data = get_prometheus_metrics()
    return PlainTextResponse(
        content=metrics_data,
        media_type=get_metrics_content_type()
    )

@router.get("/metrics/business", response_model=Dict[str, Any])
async def business_metrics(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Métriques métier pour le tableau de bord
    """
    try:
        # Statistiques des factures
        factures_query = select(
            func.count(FactureEleve.id).label('total'),
            func.count(FactureEleve.id).filter(
                FactureEleve.statut == StatutPaiement.EN_ATTENTE
            ).label('en_attente'),
            func.count(FactureEleve.id).filter(
                FactureEleve.statut == StatutPaiement.PARTIEL
            ).label('partielles'),
            func.count(FactureEleve.id).filter(
                FactureEleve.statut == StatutPaiement.COMPLETE
            ).label('payees'),
            func.sum(FactureEleve.montant_total).label('montant_total'),
            func.sum(FactureEleve.montant_paye).label('montant_paye')
        ).where(FactureEleve.tenant_id == tenant_id)
        
        factures_result = await session.execute(factures_query)
        factures_stats = factures_result.first()
        
        # Statistiques des paiements par méthode
        paiements_query = select(
            Paiement.methode_paiement,
            func.count(Paiement.id).label('nombre'),
            func.sum(Paiement.montant).label('montant_total')
        ).join(FactureEleve).where(
            FactureEleve.tenant_id == tenant_id
        ).group_by(Paiement.methode_paiement)
        
        paiements_result = await session.execute(paiements_query)
        paiements_par_methode = {
            row.methode_paiement: {
                "nombre": row.nombre,
                "montant_total": float(row.montant_total or 0)
            }
            for row in paiements_result
        }
        
        # Calculer le taux de recouvrement
        montant_total = float(factures_stats.montant_total or 0)
        montant_paye = float(factures_stats.montant_paye or 0)
        taux_recouvrement = (montant_paye / montant_total * 100) if montant_total > 0 else 0
        
        # Mettre à jour les jauges Prometheus
        update_factures_gauges(
            tenant_id=tenant_id,
            en_attente=factures_stats.en_attente or 0,
            partielles=factures_stats.partielles or 0
        )
        
        # Statistiques du cache
        cache_stats = await get_cache_stats(tenant_id)
        
        return {
            "factures": {
                "total": factures_stats.total or 0,
                "en_attente": factures_stats.en_attente or 0,
                "partielles": factures_stats.partielles or 0,
                "payees": factures_stats.payees or 0,
                "montant_total": montant_total,
                "montant_paye": montant_paye,
                "montant_restant": montant_total - montant_paye
            },
            "paiements": {
                "par_methode": paiements_par_methode,
                "taux_recouvrement": round(taux_recouvrement, 2)
            },
            "performance": {
                "cache": cache_stats
            },
            "tenant_id": tenant_id,
            "derniere_mise_a_jour": datetime.now().isoformat()
        }
        
    except Exception as e:
        return {
            "error": f"Erreur lors du calcul des métriques: {str(e)}",
            "tenant_id": tenant_id,
            "timestamp": datetime.now().isoformat()
        }

@router.get("/metrics/summary", response_model=Dict[str, Any])
async def metrics_summary(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Résumé des métriques principales
    """
    try:
        # Factures des 30 derniers jours
        date_limite = datetime.now() - timedelta(days=30)
        
        factures_recentes_query = select(
            func.count(FactureEleve.id).label('nouvelles_factures'),
            func.sum(FactureEleve.montant_total).label('montant_nouvelles_factures')
        ).where(
            and_(
                FactureEleve.tenant_id == tenant_id,
                FactureEleve.date_creation >= date_limite
            )
        )
        
        factures_recentes_result = await session.execute(factures_recentes_query)
        factures_recentes = factures_recentes_result.first()
        
        # Paiements des 30 derniers jours
        paiements_recents_query = select(
            func.count(Paiement.id).label('nouveaux_paiements'),
            func.sum(Paiement.montant).label('montant_nouveaux_paiements')
        ).join(FactureEleve).where(
            and_(
                FactureEleve.tenant_id == tenant_id,
                Paiement.date_creation >= date_limite
            )
        )
        
        paiements_recents_result = await session.execute(paiements_recents_query)
        paiements_recents = paiements_recents_result.first()
        
        return {
            "periode": "30_derniers_jours",
            "nouvelles_factures": factures_recentes.nouvelles_factures or 0,
            "montant_nouvelles_factures": float(factures_recentes.montant_nouvelles_factures or 0),
            "nouveaux_paiements": paiements_recents.nouveaux_paiements or 0,
            "montant_nouveaux_paiements": float(paiements_recents.montant_nouveaux_paiements or 0),
            "tenant_id": tenant_id,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        return {
            "error": f"Erreur lors du calcul du résumé: {str(e)}",
            "tenant_id": tenant_id,
            "timestamp": datetime.now().isoformat()
        }

@router.get("/metrics/cache", response_model=Dict[str, Any])
async def cache_metrics(
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Métriques du cache Redis
    """
    cache_stats = await get_cache_stats(tenant_id)
    
    return {
        "tenant_id": tenant_id,
        "cache_stats": cache_stats,
        "timestamp": datetime.now().isoformat()
    }

@router.post("/metrics/reset-counters")
async def reset_counters(
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Reset des compteurs pour maintenance (développement uniquement)
    """
    # Note: En production, cette fonction devrait être protégée
    # ou désactivée complètement
    
    return {
        "message": "Compteurs réinitialisés",
        "tenant_id": tenant_id,
        "timestamp": datetime.now().isoformat()
    }
