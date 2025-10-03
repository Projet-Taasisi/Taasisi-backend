"""
Utilitaires de validation multi-tenant pour le reporting-service.

Ce module fournit des outils pour garantir l'isolation stricte des données
entre les différents tenants (écoles) du système.
"""

import logging
from functools import wraps
from typing import Optional, Dict, Any, Callable
from fastapi import HTTPException, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import TokenData, get_token_data
from app.models.reports import Report
from app.exceptions import PermissionDeniedException, NotFoundException
from app.core.config import settings

logger = logging.getLogger(settings.SERVICE_NAME)


class TenantValidator:
    """Classe utilitaire pour la validation multi-tenant"""
    
    @staticmethod
    def validate_tenant_access(token_data: TokenData, required_tenant_id: Optional[int] = None) -> bool:
        """
        Valide que l'utilisateur a accès au tenant spécifié.
        
        Args:
            token_data: Données du token JWT
            required_tenant_id: ID du tenant requis (optionnel)
            
        Returns:
            bool: True si l'accès est autorisé
            
        Raises:
            PermissionDeniedException: Si l'accès est refusé
        """
        user_tenant_id = token_data.ecole_id
        user_role = token_data.role
        
        # Super admin a accès à tous les tenants
        if user_role == "ROLE_SUPER_ADMIN":
            return True
            
        # Si aucun tenant spécifique requis, vérifier que l'utilisateur a un tenant
        if required_tenant_id is None:
            if user_tenant_id is None:
                logger.warning(f"Utilisateur {token_data.sub} sans tenant_id tente d'accéder aux données")
                raise PermissionDeniedException("Accès refusé : aucun tenant associé")
            return True
            
        # Vérifier que l'utilisateur appartient au tenant requis
        if user_tenant_id != required_tenant_id:
            logger.warning(
                f"Tentative d'accès cross-tenant détectée : "
                f"utilisateur {token_data.sub} (tenant {user_tenant_id}) "
                f"tente d'accéder au tenant {required_tenant_id}"
            )
            raise PermissionDeniedException(
                f"Accès refusé : vous n'avez pas accès aux données du tenant {required_tenant_id}"
            )
            
        return True
    
    @staticmethod
    async def validate_report_access(
        report_id: int,
        token_data: TokenData,
        db: AsyncSession
    ) -> Report:
        """
        Valide l'accès à un rapport spécifique et retourne le rapport.
        
        Args:
            report_id: ID du rapport
            token_data: Données du token JWT
            db: Session de base de données
            
        Returns:
            Report: Le rapport si l'accès est autorisé
            
        Raises:
            NotFoundException: Si le rapport n'existe pas
            PermissionDeniedException: Si l'accès est refusé
        """
        # Récupérer le rapport
        result = await db.execute(
            select(Report).where(Report.id == report_id)
        )
        report = result.scalar_one_or_none()
        
        if not report:
            raise NotFoundException(f"Rapport {report_id} non trouvé")
            
        # Valider l'accès au tenant du rapport
        TenantValidator.validate_tenant_access(token_data, report.ecole_id)
        
        return report
    
    @staticmethod
    def extract_tenant_from_params(params: Dict[str, Any]) -> Optional[int]:
        """
        Extrait le tenant_id des paramètres de rapport.
        
        Args:
            params: Paramètres du rapport
            
        Returns:
            Optional[int]: L'ID du tenant si trouvé
        """
        # Chercher ecole_id dans les paramètres
        if isinstance(params, dict):
            return params.get("ecole_id")
        return None


def validate_tenant_access_dependency(
    required_tenant_id: Optional[int] = None
) -> Callable:
    """
    Dépendance FastAPI pour valider l'accès multi-tenant.
    
    Args:
        required_tenant_id: ID du tenant requis (optionnel)
        
    Returns:
        Callable: Fonction de dépendance
    """
    def dependency(token_data: TokenData = Depends(get_token_data)) -> TokenData:
        TenantValidator.validate_tenant_access(token_data, required_tenant_id)
        return token_data
    
    return dependency


def require_tenant_access(required_tenant_id: Optional[int] = None):
    """
    Décorateur pour valider automatiquement l'accès multi-tenant sur les endpoints.
    
    Args:
        required_tenant_id: ID du tenant requis (optionnel)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Chercher token_data dans les arguments
            token_data = None
            for arg in args:
                if isinstance(arg, TokenData):
                    token_data = arg
                    break
            
            if not token_data:
                # Chercher dans les kwargs
                token_data = kwargs.get('token_data')
            
            if not token_data:
                raise HTTPException(
                    status_code=401,
                    detail="Token d'authentification requis"
                )
            
            # Valider l'accès
            TenantValidator.validate_tenant_access(token_data, required_tenant_id)
            
            return await func(*args, **kwargs)
        
        return wrapper
    return decorator


def validate_report_parameters(params: Dict[str, Any], token_data: TokenData) -> Dict[str, Any]:
    """
    Valide et nettoie les paramètres de rapport pour garantir l'isolation multi-tenant.
    
    Args:
        params: Paramètres du rapport
        token_data: Données du token JWT
        
    Returns:
        Dict[str, Any]: Paramètres validés et nettoyés
        
    Raises:
        PermissionDeniedException: Si les paramètres violent l'isolation multi-tenant
    """
    if not isinstance(params, dict):
        return params
    
    # Extraire le tenant_id des paramètres
    param_tenant_id = TenantValidator.extract_tenant_from_params(params)
    
    # Si un tenant_id est spécifié dans les paramètres, valider l'accès
    if param_tenant_id is not None:
        TenantValidator.validate_tenant_access(token_data, param_tenant_id)
    else:
        # Si aucun tenant_id dans les paramètres, ajouter celui de l'utilisateur
        if token_data.role != "ROLE_SUPER_ADMIN" and token_data.ecole_id:
            params["ecole_id"] = token_data.ecole_id
    
    return params


async def validate_cross_tenant_access(
    request: Request,
    token_data: TokenData = Depends(get_token_data)
) -> TokenData:
    """
    Dépendance FastAPI pour détecter et bloquer les tentatives d'accès cross-tenant.
    
    Args:
        request: Requête FastAPI
        token_data: Données du token JWT
        
    Returns:
        TokenData: Données du token validées
        
    Raises:
        PermissionDeniedException: Si une tentative cross-tenant est détectée
    """
    # Extraire les paramètres de la requête
    path_params = request.path_params
    query_params = dict(request.query_params)
    
    # Chercher des références à des tenant_id dans les paramètres
    suspicious_params = []
    
    for param_name, param_value in {**path_params, **query_params}.items():
        if "ecole" in param_name.lower() and param_name != "ecole_id":
            continue
            
        if param_name in ["ecole_id", "tenant_id", "school_id"]:
            try:
                tenant_id = int(param_value)
                if token_data.role != "ROLE_SUPER_ADMIN" and token_data.ecole_id != tenant_id:
                    suspicious_params.append(f"{param_name}={tenant_id}")
            except (ValueError, TypeError):
                pass
    
    if suspicious_params:
        logger.warning(
            f"Tentative d'accès cross-tenant détectée : "
            f"utilisateur {token_data.sub} (tenant {token_data.ecole_id}) "
            f"avec paramètres suspects : {', '.join(suspicious_params)}"
        )
        raise PermissionDeniedException(
            "Accès refusé : tentative d'accès à des données d'un autre tenant détectée"
        )
    
    return token_data


class TenantAuditLogger:
    """Logger spécialisé pour l'audit des accès multi-tenant"""
    
    @staticmethod
    def log_tenant_access(
        user_id: str,
        user_tenant_id: Optional[int],
        requested_tenant_id: Optional[int],
        endpoint: str,
        action: str,
        success: bool,
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Enregistre un accès tenant pour audit.
        
        Args:
            user_id: ID de l'utilisateur
            user_tenant_id: Tenant de l'utilisateur
            requested_tenant_id: Tenant demandé
            endpoint: Endpoint accédé
            action: Action effectuée
            success: Succès de l'opération
            details: Détails supplémentaires
        """
        log_entry = {
            "event": "tenant_access",
            "user_id": user_id,
            "user_tenant_id": user_tenant_id,
            "requested_tenant_id": requested_tenant_id,
            "endpoint": endpoint,
            "action": action,
            "success": success,
            "timestamp": logger.handlers[0].formatter.formatTime(
                logging.LogRecord("", 0, "", 0, "", (), None)
            ) if logger.handlers else None
        }
        
        if details:
            log_entry.update(details)
        
        if success:
            logger.info(f"Accès tenant autorisé : {log_entry}")
        else:
            logger.warning(f"Accès tenant refusé : {log_entry}")
    
    @staticmethod
    def log_report_access(
        user_id: str,
        report_id: int,
        report_tenant_id: Optional[int],
        action: str,
        success: bool,
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Enregistre un accès à un rapport pour audit.
        
        Args:
            user_id: ID de l'utilisateur
            report_id: ID du rapport
            report_tenant_id: Tenant du rapport
            action: Action effectuée
            success: Succès de l'opération
            details: Détails supplémentaires
        """
        log_entry = {
            "event": "report_access",
            "user_id": user_id,
            "report_id": report_id,
            "report_tenant_id": report_tenant_id,
            "action": action,
            "success": success
        }
        
        if details:
            log_entry.update(details)
        
        if success:
            logger.info(f"Accès rapport autorisé : {log_entry}")
        else:
            logger.warning(f"Accès rapport refusé : {log_entry}")
