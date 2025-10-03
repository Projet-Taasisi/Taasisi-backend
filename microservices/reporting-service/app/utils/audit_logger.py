"""
Module d'audit logging avancé pour le reporting-service

Ce module fournit des fonctionnalités de logging structuré pour :
- Tracer tous les accès aux rapports sensibles
- Logger les violations de sécurité multi-tenant
- Enregistrer les actions administratives critiques
- Générer des métriques de sécurité pour monitoring
"""

import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from enum import Enum
import asyncio
from contextlib import asynccontextmanager

from app.core.config import settings


class AuditAction(str, Enum):
    """Types d'actions auditées"""
    # Actions de lecture
    READ_REPORT = "READ_REPORT"
    LIST_REPORTS = "LIST_REPORTS"
    DOWNLOAD_FILE = "DOWNLOAD_FILE"
    
    # Actions de modification
    CREATE_REPORT = "CREATE_REPORT"
    UPDATE_REPORT = "UPDATE_REPORT"
    DELETE_REPORT = "DELETE_REPORT"
    
    # Actions administratives
    ADMIN_ACCESS = "ADMIN_ACCESS"
    BULK_OPERATION = "BULK_OPERATION"
    
    # Violations de sécurité
    CROSS_TENANT_ACCESS = "CROSS_TENANT_ACCESS"
    UNAUTHORIZED_ACCESS = "UNAUTHORIZED_ACCESS"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    INVALID_TOKEN = "INVALID_TOKEN"


class SecurityViolationType(str, Enum):
    """Types de violations de sécurité"""
    CROSS_TENANT_ACCESS = "CROSS_TENANT_ACCESS"
    INSUFFICIENT_PERMISSIONS = "INSUFFICIENT_PERMISSIONS"
    INVALID_AUTHENTICATION = "INVALID_AUTHENTICATION"
    SUSPICIOUS_ACTIVITY = "SUSPICIOUS_ACTIVITY"
    DATA_EXFILTRATION_ATTEMPT = "DATA_EXFILTRATION_ATTEMPT"


# Configuration du logger d'audit
audit_logger = logging.getLogger("reporting_service.audit")
audit_logger.setLevel(logging.INFO)

# Handler pour fichier d'audit dédié
if not audit_logger.handlers:
    audit_handler = logging.FileHandler("logs/audit.log")
    audit_formatter = logging.Formatter(
        '%(asctime)s - AUDIT - %(levelname)s - %(message)s'
    )
    audit_handler.setFormatter(audit_formatter)
    audit_logger.addHandler(audit_handler)
    
    # Handler pour stdout en développement
    if settings.ENVIRONMENT == "development":
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(audit_formatter)
        audit_logger.addHandler(console_handler)


class AuditLogger:
    """Classe principale pour l'audit logging"""
    
    @staticmethod
    def _create_base_log_entry(
        user_id: str,
        tenant_id: Optional[str],
        action: AuditAction,
        **kwargs
    ) -> Dict[str, Any]:
        """Crée une entrée de log de base avec les informations communes"""
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "user_id": user_id,
            "tenant_id": tenant_id,
            "action": action.value,
            "service": "reporting-service",
            "environment": settings.ENVIRONMENT,
            **kwargs
        }
    
    @staticmethod
    async def log_report_access(
        user_id: str,
        tenant_id: str,
        action: AuditAction,
        resource_id: str,
        resource_type: str = "report",
        additional_data: Optional[Dict[str, Any]] = None,
        **kwargs
    ):
        """
        Log des accès aux rapports
        
        Args:
            user_id: ID de l'utilisateur
            tenant_id: ID du tenant
            action: Type d'action effectuée
            resource_id: ID de la ressource accédée
            resource_type: Type de ressource (report, file, etc.)
            additional_data: Données additionnelles contextuelles
        """
        log_entry = AuditLogger._create_base_log_entry(
            user_id=user_id,
            tenant_id=tenant_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            **kwargs
        )
        
        if additional_data:
            log_entry["additional_data"] = additional_data
        
        audit_logger.info(json.dumps(log_entry, ensure_ascii=False))
    
    @staticmethod
    async def log_security_violation(
        user_id: str,
        violation_type: SecurityViolationType,
        attempted_resource: str,
        tenant_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        additional_context: Optional[Dict[str, Any]] = None,
        **kwargs
    ):
        """
        Log des violations de sécurité
        
        Args:
            user_id: ID de l'utilisateur ayant tenté l'action
            violation_type: Type de violation
            attempted_resource: Ressource que l'utilisateur a tenté d'accéder
            tenant_id: ID du tenant de l'utilisateur
            ip_address: Adresse IP de l'utilisateur
            user_agent: User agent du navigateur
            additional_context: Contexte additionnel
        """
        log_entry = AuditLogger._create_base_log_entry(
            user_id=user_id,
            tenant_id=tenant_id,
            action=AuditAction.CROSS_TENANT_ACCESS,
            **kwargs
        )
        
        log_entry.update({
            "violation_type": violation_type.value,
            "attempted_resource": attempted_resource,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "severity": "HIGH" if violation_type in [
                SecurityViolationType.CROSS_TENANT_ACCESS,
                SecurityViolationType.DATA_EXFILTRATION_ATTEMPT
            ] else "MEDIUM"
        })
        
        if additional_context:
            log_entry["additional_context"] = additional_context
        
        audit_logger.warning(json.dumps(log_entry, ensure_ascii=False))
    
    @staticmethod
    async def log_admin_action(
        user_id: str,
        tenant_id: Optional[str],
        action: AuditAction,
        target_resource: str,
        changes_made: Optional[Dict[str, Any]] = None,
        justification: Optional[str] = None,
        **kwargs
    ):
        """
        Log des actions administratives critiques
        
        Args:
            user_id: ID de l'administrateur
            tenant_id: ID du tenant (None pour super admin)
            action: Action effectuée
            target_resource: Ressource cible
            changes_made: Détail des changements effectués
            justification: Justification de l'action
        """
        log_entry = AuditLogger._create_base_log_entry(
            user_id=user_id,
            tenant_id=tenant_id,
            action=action,
            **kwargs
        )
        
        log_entry.update({
            "target_resource": target_resource,
            "admin_action": True,
            "severity": "HIGH"
        })
        
        if changes_made:
            log_entry["changes_made"] = changes_made
        
        if justification:
            log_entry["justification"] = justification
        
        audit_logger.info(json.dumps(log_entry, ensure_ascii=False))
    
    @staticmethod
    async def log_performance_metrics(
        endpoint: str,
        response_time_ms: float,
        tenant_id: str,
        user_id: str,
        status_code: int,
        **kwargs
    ):
        """
        Log des métriques de performance pour monitoring
        
        Args:
            endpoint: Endpoint appelé
            response_time_ms: Temps de réponse en millisecondes
            tenant_id: ID du tenant
            user_id: ID de l'utilisateur
            status_code: Code de statut HTTP
        """
        log_entry = AuditLogger._create_base_log_entry(
            user_id=user_id,
            tenant_id=tenant_id,
            action=AuditAction.READ_REPORT,  # Action générique pour les métriques
            **kwargs
        )
        
        log_entry.update({
            "metric_type": "PERFORMANCE",
            "endpoint": endpoint,
            "response_time_ms": response_time_ms,
            "status_code": status_code,
            "performance_threshold_exceeded": response_time_ms > 5000  # 5 secondes
        })
        
        # Log en warning si performance dégradée
        if response_time_ms > 5000:
            audit_logger.warning(json.dumps(log_entry, ensure_ascii=False))
        else:
            audit_logger.info(json.dumps(log_entry, ensure_ascii=False))


@asynccontextmanager
async def audit_context(
    user_id: str,
    tenant_id: str,
    action: AuditAction,
    resource_id: str,
    **kwargs
):
    """
    Context manager pour l'audit automatique des opérations
    
    Usage:
        async with audit_context(user_id, tenant_id, AuditAction.READ_REPORT, report_id):
            # Opération auditée
            result = await some_operation()
    """
    start_time = datetime.utcnow()
    
    try:
        # Log du début de l'opération
        await AuditLogger.log_report_access(
            user_id=user_id,
            tenant_id=tenant_id,
            action=action,
            resource_id=resource_id,
            operation_status="STARTED",
            **kwargs
        )
        
        yield
        
        # Log de la réussite
        end_time = datetime.utcnow()
        duration_ms = (end_time - start_time).total_seconds() * 1000
        
        await AuditLogger.log_report_access(
            user_id=user_id,
            tenant_id=tenant_id,
            action=action,
            resource_id=resource_id,
            operation_status="SUCCESS",
            duration_ms=duration_ms,
            **kwargs
        )
        
    except Exception as e:
        # Log de l'erreur
        end_time = datetime.utcnow()
        duration_ms = (end_time - start_time).total_seconds() * 1000
        
        await AuditLogger.log_report_access(
            user_id=user_id,
            tenant_id=tenant_id,
            action=action,
            resource_id=resource_id,
            operation_status="ERROR",
            duration_ms=duration_ms,
            error_message=str(e),
            **kwargs
        )
        
        raise


# Fonctions de convenance pour l'utilisation dans les endpoints
async def log_report_access(
    user_id: str,
    tenant_id: str,
    action: AuditAction,
    resource_id: str,
    **kwargs
):
    """Fonction de convenance pour logger les accès aux rapports"""
    await AuditLogger.log_report_access(
        user_id=user_id,
        tenant_id=tenant_id,
        action=action,
        resource_id=resource_id,
        **kwargs
    )


async def log_security_violation(
    user_id: str,
    violation_type: SecurityViolationType,
    attempted_resource: str,
    tenant_id: Optional[str] = None,
    **kwargs
):
    """Fonction de convenance pour logger les violations de sécurité"""
    await AuditLogger.log_security_violation(
        user_id=user_id,
        violation_type=violation_type,
        attempted_resource=attempted_resource,
        tenant_id=tenant_id,
        **kwargs
    )


async def log_admin_action(
    user_id: str,
    tenant_id: Optional[str],
    action: AuditAction,
    target_resource: str,
    **kwargs
):
    """Fonction de convenance pour logger les actions admin"""
    await AuditLogger.log_admin_action(
        user_id=user_id,
        tenant_id=tenant_id,
        action=action,
        target_resource=target_resource,
        **kwargs
    )


# Décorateur pour l'audit automatique
def audit_endpoint(action: AuditAction, resource_param: str = "report_id"):
    """
    Décorateur pour l'audit automatique des endpoints
    
    Args:
        action: Type d'action à auditer
        resource_param: Nom du paramètre contenant l'ID de la ressource
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Extraire les informations nécessaires des arguments
            request = kwargs.get('request')
            token_data = kwargs.get('token_data')
            resource_id = kwargs.get(resource_param, "unknown")
            
            if token_data:
                async with audit_context(
                    user_id=token_data.user_uuid,
                    tenant_id=token_data.tenant_id,
                    action=action,
                    resource_id=str(resource_id),
                    endpoint=request.url.path if request else "unknown"
                ):
                    return await func(*args, **kwargs)
            else:
                return await func(*args, **kwargs)
        
        return wrapper
    return decorator
