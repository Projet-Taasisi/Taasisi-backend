"""
Module de monitoring sécuritaire pour le reporting-service

Ce module fournit des métriques de sécurité, des alertes et des dashboards
pour surveiller les violations de sécurité et les tentatives d'accès malveillants.
"""

import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from collections import defaultdict, deque
from dataclasses import dataclass
import asyncio
import json
import logging

from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
from app.core.config import settings


# Métriques Prometheus pour la sécurité
security_registry = CollectorRegistry()

# Compteurs de violations de sécurité
security_violations_total = Counter(
    'reporting_security_violations_total',
    'Total des violations de sécurité détectées',
    ['violation_type', 'tenant_id', 'user_role'],
    registry=security_registry
)

# Compteur d'accès cross-tenant bloqués
cross_tenant_access_blocked = Counter(
    'reporting_cross_tenant_blocked_total',
    'Tentatives d\'accès cross-tenant bloquées',
    ['source_tenant', 'target_tenant', 'resource_type'],
    registry=security_registry
)

# Compteur d'authentifications échouées
failed_authentications = Counter(
    'reporting_failed_auth_total',
    'Authentifications échouées',
    ['reason', 'user_agent'],
    registry=security_registry
)

# Histogramme des temps de validation de sécurité
security_validation_duration = Histogram(
    'reporting_security_validation_seconds',
    'Durée de validation de sécurité',
    ['validation_type'],
    registry=security_registry
)

# Gauge du nombre d'utilisateurs actifs par tenant
active_users_per_tenant = Gauge(
    'reporting_active_users_per_tenant',
    'Nombre d\'utilisateurs actifs par tenant',
    ['tenant_id'],
    registry=security_registry
)

# Gauge des alertes de sécurité actives
active_security_alerts = Gauge(
    'reporting_active_security_alerts',
    'Nombre d\'alertes de sécurité actives',
    ['severity'],
    registry=security_registry
)


@dataclass
class SecurityAlert:
    """Alerte de sécurité"""
    id: str
    timestamp: datetime
    severity: str  # LOW, MEDIUM, HIGH, CRITICAL
    alert_type: str
    tenant_id: Optional[str]
    user_id: Optional[str]
    description: str
    details: Dict[str, Any]
    resolved: bool = False
    resolved_at: Optional[datetime] = None


class SecurityMonitor:
    """Moniteur de sécurité principal"""
    
    def __init__(self):
        self.active_alerts: Dict[str, SecurityAlert] = {}
        self.recent_violations: deque = deque(maxlen=1000)  # Garder les 1000 dernières violations
        self.user_activity: Dict[str, Dict[str, Any]] = defaultdict(dict)
        self.suspicious_patterns: Dict[str, List[Dict]] = defaultdict(list)
        self.logger = logging.getLogger("security_monitor")
    
    async def record_security_violation(
        self,
        violation_type: str,
        tenant_id: Optional[str],
        user_id: str,
        user_role: str,
        details: Dict[str, Any]
    ):
        """Enregistre une violation de sécurité"""
        
        # Incrémenter les métriques Prometheus
        security_violations_total.labels(
            violation_type=violation_type,
            tenant_id=tenant_id or "unknown",
            user_role=user_role
        ).inc()
        
        # Enregistrer la violation
        violation = {
            "timestamp": datetime.utcnow(),
            "violation_type": violation_type,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "user_role": user_role,
            "details": details
        }
        
        self.recent_violations.append(violation)
        
        # Analyser les patterns suspects
        await self._analyze_suspicious_patterns(user_id, violation)
        
        # Créer une alerte si nécessaire
        await self._create_alert_if_needed(violation)
        
        self.logger.warning(f"Security violation recorded: {violation_type} by {user_id}")
    
    async def record_cross_tenant_attempt(
        self,
        source_tenant: str,
        target_tenant: str,
        resource_type: str,
        user_id: str,
        blocked: bool = True
    ):
        """Enregistre une tentative d'accès cross-tenant"""
        
        if blocked:
            cross_tenant_access_blocked.labels(
                source_tenant=source_tenant,
                target_tenant=target_tenant,
                resource_type=resource_type
            ).inc()
        
        # Enregistrer pour analyse de patterns
        attempt = {
            "timestamp": datetime.utcnow(),
            "source_tenant": source_tenant,
            "target_tenant": target_tenant,
            "resource_type": resource_type,
            "user_id": user_id,
            "blocked": blocked
        }
        
        self.suspicious_patterns[user_id].append(attempt)
        
        # Nettoyer les anciens patterns (garder seulement les 24 dernières heures)
        cutoff = datetime.utcnow() - timedelta(hours=24)
        self.suspicious_patterns[user_id] = [
            p for p in self.suspicious_patterns[user_id]
            if p["timestamp"] > cutoff
        ]
    
    async def record_failed_authentication(
        self,
        reason: str,
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None
    ):
        """Enregistre une authentification échouée"""
        
        failed_authentications.labels(
            reason=reason,
            user_agent=user_agent or "unknown"
        ).inc()
        
        # Analyser les tentatives de brute force
        if ip_address:
            await self._analyze_brute_force_attempts(ip_address, reason)
    
    async def update_user_activity(
        self,
        user_id: str,
        tenant_id: str,
        action: str,
        resource_type: str
    ):
        """Met à jour l'activité utilisateur"""
        
        now = datetime.utcnow()
        
        if user_id not in self.user_activity:
            self.user_activity[user_id] = {
                "tenant_id": tenant_id,
                "first_seen": now,
                "last_seen": now,
                "actions": defaultdict(int),
                "resources_accessed": set()
            }
        
        activity = self.user_activity[user_id]
        activity["last_seen"] = now
        activity["actions"][action] += 1
        activity["resources_accessed"].add(resource_type)
        
        # Mettre à jour la métrique des utilisateurs actifs
        active_users_per_tenant.labels(tenant_id=tenant_id).set(
            len([u for u in self.user_activity.values() 
                 if u["tenant_id"] == tenant_id and 
                 u["last_seen"] > now - timedelta(minutes=30)])
        )
    
    async def _analyze_suspicious_patterns(self, user_id: str, violation: Dict):
        """Analyse les patterns suspects d'un utilisateur"""
        
        user_violations = [
            v for v in self.recent_violations
            if v["user_id"] == user_id and 
            v["timestamp"] > datetime.utcnow() - timedelta(hours=1)
        ]
        
        # Alerte si plus de 5 violations en 1 heure
        if len(user_violations) >= 5:
            await self._create_alert(
                alert_type="SUSPICIOUS_ACTIVITY",
                severity="HIGH",
                tenant_id=violation.get("tenant_id"),
                user_id=user_id,
                description=f"Utilisateur {user_id} a généré {len(user_violations)} violations en 1 heure",
                details={"violations": user_violations}
            )
    
    async def _analyze_brute_force_attempts(self, ip_address: str, reason: str):
        """Analyse les tentatives de brute force"""
        
        # Compter les échecs récents pour cette IP
        recent_failures = sum(
            1 for v in self.recent_violations
            if v.get("details", {}).get("ip_address") == ip_address and
            v["timestamp"] > datetime.utcnow() - timedelta(minutes=15)
        )
        
        # Alerte si plus de 10 échecs en 15 minutes
        if recent_failures >= 10:
            await self._create_alert(
                alert_type="BRUTE_FORCE_ATTEMPT",
                severity="CRITICAL",
                tenant_id=None,
                user_id=None,
                description=f"Tentative de brute force détectée depuis {ip_address}",
                details={"ip_address": ip_address, "failure_count": recent_failures}
            )
    
    async def _create_alert_if_needed(self, violation: Dict):
        """Crée une alerte si la violation le justifie"""
        
        high_severity_violations = [
            "CROSS_TENANT_ACCESS",
            "DATA_EXFILTRATION_ATTEMPT",
            "PRIVILEGE_ESCALATION"
        ]
        
        if violation["violation_type"] in high_severity_violations:
            await self._create_alert(
                alert_type=violation["violation_type"],
                severity="HIGH",
                tenant_id=violation.get("tenant_id"),
                user_id=violation["user_id"],
                description=f"Violation de sécurité critique : {violation['violation_type']}",
                details=violation["details"]
            )
    
    async def _create_alert(
        self,
        alert_type: str,
        severity: str,
        tenant_id: Optional[str],
        user_id: Optional[str],
        description: str,
        details: Dict[str, Any]
    ):
        """Crée une nouvelle alerte de sécurité"""
        
        alert_id = f"{alert_type}_{int(time.time())}"
        
        alert = SecurityAlert(
            id=alert_id,
            timestamp=datetime.utcnow(),
            severity=severity,
            alert_type=alert_type,
            tenant_id=tenant_id,
            user_id=user_id,
            description=description,
            details=details
        )
        
        self.active_alerts[alert_id] = alert
        
        # Mettre à jour la métrique des alertes actives
        active_security_alerts.labels(severity=severity).inc()
        
        self.logger.critical(f"Security alert created: {alert_type} - {description}")
        
        # Envoyer une notification (implémentation future)
        await self._send_alert_notification(alert)
    
    async def _send_alert_notification(self, alert: SecurityAlert):
        """Envoie une notification pour l'alerte (placeholder)"""
        # TODO: Implémenter l'envoi de notifications (email, Slack, etc.)
        pass
    
    async def resolve_alert(self, alert_id: str, resolved_by: str):
        """Résout une alerte de sécurité"""
        
        if alert_id in self.active_alerts:
            alert = self.active_alerts[alert_id]
            alert.resolved = True
            alert.resolved_at = datetime.utcnow()
            
            # Décrémenter la métrique
            active_security_alerts.labels(severity=alert.severity).dec()
            
            self.logger.info(f"Security alert resolved: {alert_id} by {resolved_by}")
    
    def get_security_dashboard_data(self) -> Dict[str, Any]:
        """Retourne les données pour le dashboard de sécurité"""
        
        now = datetime.utcnow()
        last_24h = now - timedelta(hours=24)
        
        # Violations récentes
        recent_violations = [
            v for v in self.recent_violations
            if v["timestamp"] > last_24h
        ]
        
        # Statistiques par type de violation
        violation_stats = defaultdict(int)
        for violation in recent_violations:
            violation_stats[violation["violation_type"]] += 1
        
        # Alertes actives par sévérité
        alerts_by_severity = defaultdict(int)
        for alert in self.active_alerts.values():
            if not alert.resolved:
                alerts_by_severity[alert.severity] += 1
        
        # Top utilisateurs suspects
        user_violation_counts = defaultdict(int)
        for violation in recent_violations:
            user_violation_counts[violation["user_id"]] += 1
        
        top_suspicious_users = sorted(
            user_violation_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10]
        
        return {
            "timestamp": now.isoformat(),
            "summary": {
                "total_violations_24h": len(recent_violations),
                "active_alerts": len([a for a in self.active_alerts.values() if not a.resolved]),
                "unique_users_with_violations": len(user_violation_counts),
                "total_active_users": len(self.user_activity)
            },
            "violation_stats": dict(violation_stats),
            "alerts_by_severity": dict(alerts_by_severity),
            "top_suspicious_users": top_suspicious_users,
            "recent_alerts": [
                {
                    "id": alert.id,
                    "timestamp": alert.timestamp.isoformat(),
                    "severity": alert.severity,
                    "type": alert.alert_type,
                    "description": alert.description,
                    "resolved": alert.resolved
                }
                for alert in sorted(
                    self.active_alerts.values(),
                    key=lambda a: a.timestamp,
                    reverse=True
                )[:20]
            ]
        }
    
    def get_prometheus_metrics(self) -> str:
        """Retourne les métriques Prometheus"""
        return generate_latest(security_registry).decode('utf-8')


# Instance globale du moniteur de sécurité
security_monitor = SecurityMonitor()


# Fonctions de convenance pour l'utilisation dans les endpoints
async def record_security_violation(
    violation_type: str,
    tenant_id: Optional[str],
    user_id: str,
    user_role: str,
    **details
):
    """Enregistre une violation de sécurité"""
    await security_monitor.record_security_violation(
        violation_type, tenant_id, user_id, user_role, details
    )


async def record_cross_tenant_attempt(
    source_tenant: str,
    target_tenant: str,
    resource_type: str,
    user_id: str,
    blocked: bool = True
):
    """Enregistre une tentative d'accès cross-tenant"""
    await security_monitor.record_cross_tenant_attempt(
        source_tenant, target_tenant, resource_type, user_id, blocked
    )


async def update_user_activity(
    user_id: str,
    tenant_id: str,
    action: str,
    resource_type: str
):
    """Met à jour l'activité utilisateur"""
    await security_monitor.update_user_activity(
        user_id, tenant_id, action, resource_type
    )


def get_security_dashboard_data() -> Dict[str, Any]:
    """Retourne les données du dashboard de sécurité"""
    return security_monitor.get_security_dashboard_data()


def get_prometheus_metrics() -> str:
    """Retourne les métriques Prometheus"""
    return security_monitor.get_prometheus_metrics()
