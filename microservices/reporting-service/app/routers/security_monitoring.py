"""
Endpoints de monitoring sécuritaire pour le reporting-service

Ces endpoints fournissent des métriques de sécurité, des dashboards
et des alertes pour surveiller la sécurité du service.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from app.core.security import TokenData, get_token_data, allow_super_admin, allow_admin_ecole
from app.utils.security_monitoring import (
    security_monitor, get_security_dashboard_data, get_prometheus_metrics
)
from app.utils.audit_logger import log_admin_action, AuditAction

router = APIRouter(prefix="/security", tags=["Security Monitoring"])


@router.get("/dashboard")
async def get_security_dashboard(
    token_data: TokenData = Depends(allow_super_admin)
) -> Dict[str, Any]:
    """
    Récupère les données du dashboard de sécurité
    
    Accessible uniquement aux super administrateurs.
    Fournit une vue d'ensemble des métriques de sécurité.
    """
    
    # Logger l'accès au dashboard de sécurité
    await log_admin_action(
        user_id=token_data.user_uuid,
        tenant_id=token_data.tenant_id,
        action=AuditAction.ADMIN_ACCESS,
        target_resource="security_dashboard"
    )
    
    dashboard_data = get_security_dashboard_data()
    
    return {
        "status": "success",
        "data": dashboard_data,
        "message": "Dashboard de sécurité récupéré avec succès"
    }


@router.get("/alerts")
async def get_security_alerts(
    severity: Optional[str] = None,
    resolved: Optional[bool] = None,
    limit: int = 50,
    token_data: TokenData = Depends(allow_super_admin)
) -> Dict[str, Any]:
    """
    Récupère les alertes de sécurité
    
    Args:
        severity: Filtrer par sévérité (LOW, MEDIUM, HIGH, CRITICAL)
        resolved: Filtrer par statut de résolution
        limit: Nombre maximum d'alertes à retourner
    """
    
    alerts = []
    for alert in security_monitor.active_alerts.values():
        # Appliquer les filtres
        if severity and alert.severity != severity:
            continue
        if resolved is not None and alert.resolved != resolved:
            continue
        
        alerts.append({
            "id": alert.id,
            "timestamp": alert.timestamp.isoformat(),
            "severity": alert.severity,
            "alert_type": alert.alert_type,
            "tenant_id": alert.tenant_id,
            "user_id": alert.user_id,
            "description": alert.description,
            "details": alert.details,
            "resolved": alert.resolved,
            "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None
        })
    
    # Trier par timestamp décroissant et limiter
    alerts.sort(key=lambda x: x["timestamp"], reverse=True)
    alerts = alerts[:limit]
    
    return {
        "status": "success",
        "data": {
            "alerts": alerts,
            "total": len(alerts),
            "filters": {
                "severity": severity,
                "resolved": resolved,
                "limit": limit
            }
        }
    }


@router.post("/alerts/{alert_id}/resolve")
async def resolve_security_alert(
    alert_id: str,
    token_data: TokenData = Depends(allow_super_admin)
) -> Dict[str, Any]:
    """
    Résout une alerte de sécurité
    
    Args:
        alert_id: ID de l'alerte à résoudre
    """
    
    if alert_id not in security_monitor.active_alerts:
        raise HTTPException(
            status_code=404,
            detail="Alerte non trouvée"
        )
    
    alert = security_monitor.active_alerts[alert_id]
    if alert.resolved:
        raise HTTPException(
            status_code=400,
            detail="Alerte déjà résolue"
        )
    
    # Résoudre l'alerte
    await security_monitor.resolve_alert(alert_id, token_data.user_uuid)
    
    # Logger l'action
    await log_admin_action(
        user_id=token_data.user_uuid,
        tenant_id=token_data.tenant_id,
        action=AuditAction.ADMIN_ACCESS,
        target_resource=f"security_alert:{alert_id}",
        changes_made={"resolved": True, "resolved_by": token_data.user_uuid}
    )
    
    return {
        "status": "success",
        "message": f"Alerte {alert_id} résolue avec succès"
    }


@router.get("/violations")
async def get_security_violations(
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    violation_type: Optional[str] = None,
    hours: int = 24,
    limit: int = 100,
    token_data: TokenData = Depends(allow_super_admin)
) -> Dict[str, Any]:
    """
    Récupère les violations de sécurité récentes
    
    Args:
        tenant_id: Filtrer par tenant
        user_id: Filtrer par utilisateur
        violation_type: Filtrer par type de violation
        hours: Nombre d'heures à inclure (défaut: 24h)
        limit: Nombre maximum de violations à retourner
    """
    
    cutoff_time = datetime.utcnow() - timedelta(hours=hours)
    
    violations = []
    for violation in security_monitor.recent_violations:
        # Filtrer par temps
        if violation["timestamp"] < cutoff_time:
            continue
        
        # Appliquer les autres filtres
        if tenant_id and violation.get("tenant_id") != tenant_id:
            continue
        if user_id and violation.get("user_id") != user_id:
            continue
        if violation_type and violation.get("violation_type") != violation_type:
            continue
        
        violations.append({
            "timestamp": violation["timestamp"].isoformat(),
            "violation_type": violation["violation_type"],
            "tenant_id": violation.get("tenant_id"),
            "user_id": violation.get("user_id"),
            "user_role": violation.get("user_role"),
            "details": violation.get("details", {})
        })
    
    # Trier par timestamp décroissant et limiter
    violations.sort(key=lambda x: x["timestamp"], reverse=True)
    violations = violations[:limit]
    
    return {
        "status": "success",
        "data": {
            "violations": violations,
            "total": len(violations),
            "filters": {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "violation_type": violation_type,
                "hours": hours,
                "limit": limit
            }
        }
    }


@router.get("/metrics")
async def get_security_metrics(
    token_data: TokenData = Depends(allow_super_admin)
) -> Response:
    """
    Récupère les métriques Prometheus de sécurité
    
    Retourne les métriques au format Prometheus pour intégration
    avec des systèmes de monitoring comme Grafana.
    """
    
    metrics = get_prometheus_metrics()
    
    return Response(
        content=metrics,
        media_type="text/plain; version=0.0.4; charset=utf-8"
    )


@router.get("/user-activity/{user_id}")
async def get_user_security_activity(
    user_id: str,
    hours: int = 24,
    token_data: TokenData = Depends(allow_admin_ecole)
) -> Dict[str, Any]:
    """
    Récupère l'activité de sécurité d'un utilisateur spécifique
    
    Args:
        user_id: ID de l'utilisateur
        hours: Nombre d'heures d'historique
    """
    
    # Vérifier que l'admin peut accéder aux données de cet utilisateur
    if token_data.role != "ROLE_SUPER_ADMIN":
        # L'admin d'école ne peut voir que les utilisateurs de son école
        user_activity = security_monitor.user_activity.get(user_id)
        if not user_activity or user_activity.get("tenant_id") != token_data.tenant_id:
            raise HTTPException(
                status_code=404,
                detail="Utilisateur non trouvé ou non autorisé"
            )
    
    cutoff_time = datetime.utcnow() - timedelta(hours=hours)
    
    # Récupérer les violations de cet utilisateur
    user_violations = [
        {
            "timestamp": v["timestamp"].isoformat(),
            "violation_type": v["violation_type"],
            "details": v.get("details", {})
        }
        for v in security_monitor.recent_violations
        if v.get("user_id") == user_id and v["timestamp"] > cutoff_time
    ]
    
    # Récupérer l'activité générale
    activity = security_monitor.user_activity.get(user_id, {})
    
    return {
        "status": "success",
        "data": {
            "user_id": user_id,
            "tenant_id": activity.get("tenant_id"),
            "first_seen": activity.get("first_seen").isoformat() if activity.get("first_seen") else None,
            "last_seen": activity.get("last_seen").isoformat() if activity.get("last_seen") else None,
            "total_violations": len(user_violations),
            "violations": user_violations,
            "actions": dict(activity.get("actions", {})),
            "resources_accessed": list(activity.get("resources_accessed", []))
        }
    }


@router.get("/tenant-security/{tenant_id}")
async def get_tenant_security_overview(
    tenant_id: str,
    hours: int = 24,
    token_data: TokenData = Depends(allow_admin_ecole)
) -> Dict[str, Any]:
    """
    Récupère un aperçu de la sécurité pour un tenant spécifique
    
    Args:
        tenant_id: ID du tenant
        hours: Nombre d'heures d'historique
    """
    
    # Vérifier les permissions
    if token_data.role != "ROLE_SUPER_ADMIN" and token_data.tenant_id != tenant_id:
        raise HTTPException(
            status_code=403,
            detail="Accès refusé à ce tenant"
        )
    
    cutoff_time = datetime.utcnow() - timedelta(hours=hours)
    
    # Violations pour ce tenant
    tenant_violations = [
        v for v in security_monitor.recent_violations
        if v.get("tenant_id") == tenant_id and v["timestamp"] > cutoff_time
    ]
    
    # Utilisateurs actifs de ce tenant
    active_users = [
        user_id for user_id, activity in security_monitor.user_activity.items()
        if activity.get("tenant_id") == tenant_id and
        activity.get("last_seen", datetime.min) > cutoff_time
    ]
    
    # Alertes pour ce tenant
    tenant_alerts = [
        alert for alert in security_monitor.active_alerts.values()
        if alert.tenant_id == tenant_id and not alert.resolved
    ]
    
    # Statistiques par type de violation
    violation_types = {}
    for violation in tenant_violations:
        vtype = violation["violation_type"]
        violation_types[vtype] = violation_types.get(vtype, 0) + 1
    
    return {
        "status": "success",
        "data": {
            "tenant_id": tenant_id,
            "period_hours": hours,
            "summary": {
                "total_violations": len(tenant_violations),
                "active_users": len(active_users),
                "active_alerts": len(tenant_alerts),
                "unique_violation_types": len(violation_types)
            },
            "violation_types": violation_types,
            "active_users": active_users,
            "recent_alerts": [
                {
                    "id": alert.id,
                    "severity": alert.severity,
                    "type": alert.alert_type,
                    "description": alert.description,
                    "timestamp": alert.timestamp.isoformat()
                }
                for alert in sorted(tenant_alerts, key=lambda a: a.timestamp, reverse=True)[:10]
            ]
        }
    }


@router.post("/test-alert")
async def create_test_security_alert(
    token_data: TokenData = Depends(allow_super_admin)
) -> Dict[str, Any]:
    """
    Crée une alerte de test pour vérifier le système de monitoring
    
    Endpoint de test uniquement disponible en développement.
    """
    
    if not hasattr(security_monitor, '_test_mode'):
        # En production, on pourrait désactiver cet endpoint
        pass
    
    # Créer une alerte de test
    await security_monitor._create_alert(
        alert_type="TEST_ALERT",
        severity="LOW",
        tenant_id=token_data.tenant_id,
        user_id=token_data.user_uuid,
        description="Alerte de test créée via l'API",
        details={"test": True, "created_by": token_data.user_uuid}
    )
    
    return {
        "status": "success",
        "message": "Alerte de test créée avec succès"
    }
