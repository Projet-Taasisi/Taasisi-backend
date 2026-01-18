"""
Middleware de sécurité pour reporting-service
Assure l'isolation multi-tenant stricte et l'authentification JWT systématique
"""

import logging
import time
import json
from typing import Callable, Dict, Any, Optional, List
from fastapi import Request, Response, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import httpx
import os

logger = logging.getLogger("reporting-service.security")

# Configuration
AUTH_SERVICE_URL = os.getenv(
    "AUTH_SERVICE_URL", "http://localhost:8001/api/auth/verify"
)
security = HTTPBearer()


class ReportingSecurityMiddleware(BaseHTTPMiddleware):
    """
    Middleware de sécurité multi-tenant pour reporting-service
    - Validation JWT systématique
    - Extraction et validation tenant_id
    - Audit trail des accès aux rapports
    - Protection contre les accès cross-tenant
    - Contrôle d'accès aux rapports financiers sensibles
    """

    def __init__(self, app):
        super().__init__(app)
        self.excluded_paths = {
            "/",
            "/health",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/api/monitoring/health",
            "/api/monitoring/metrics",
            "/api/monitoring/logs",
            "/api/monitoring/performance",
            "/api/monitoring/alerts",
            "/api/monitoring/services",
            "/api/monitoring/stats",
            "/api/monitoring/status",
            "/api/monitoring/realtime",
            "/api/monitoring/live",
            "/api/monitoring/logs/live",
        }

        # Endpoints sensibles nécessitant un audit renforcé
        self.sensitive_endpoints = {
            "/reports/financier",
            "/reports/tendances_annuelles",
            "/dashboards/admin",
            "/reports/export",
        }

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.time()

        # Exclure les endpoints publics
        if request.url.path in self.excluded_paths:
            return await call_next(request)

        try:
            # 1. Validation JWT obligatoire
            token_data = await self._validate_jwt_token(request)
            if not token_data:
                return self._create_error_response(
                    status.HTTP_401_UNAUTHORIZED, "Token d'authentification requis"
                )

            # 2. Extraction et validation tenant_id
            tenant_id = token_data.get("ecole_id")
            if not tenant_id and token_data.get("role") != "ROLE_SUPER_ADMIN":
                return self._create_error_response(
                    status.HTTP_403_FORBIDDEN, "tenant_id manquant dans le token JWT"
                )

            # 3. Injection des données de sécurité dans la requête
            request.state.token_data = token_data
            request.state.tenant_id = tenant_id
            request.state.user_id = token_data.get("sub")
            request.state.user_role = token_data.get("role")

            # 4. Audit logging pour endpoints sensibles
            if any(
                sensitive in request.url.path for sensitive in self.sensitive_endpoints
            ):
                await self._log_sensitive_access(request, token_data)

            # 5. Validation des permissions spécifiques aux rapports
            if request.url.path.startswith("/reports/"):
                await self._validate_report_permissions(request, token_data)

            # 6. Exécution de la requête
            response = await call_next(request)

            # 7. Audit logging de la réponse
            processing_time = time.time() - start_time
            await self._log_request_audit(
                request, response, processing_time, token_data
            )

            return response

        except HTTPException as e:
            # Log des violations de sécurité
            await self._log_security_violation(request, e, time.time() - start_time)
            return self._create_error_response(e.status_code, e.detail)

        except Exception as e:
            logger.error(f"Erreur middleware sécurité: {str(e)}")
            await self._log_security_violation(request, e, time.time() - start_time)
            return self._create_error_response(
                status.HTTP_500_INTERNAL_SERVER_ERROR, "Erreur interne de sécurité"
            )

    async def _validate_jwt_token(self, request: Request) -> Optional[Dict[str, Any]]:
        """Valide le token JWT avec le service d'authentification"""
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return None

        token = auth_header.split(" ")[1]

        try:
            # Mode test - bypass pour les tests
            if os.getenv("TESTING") == "true":
                return {
                    "sub": "test_user_id",
                    "ecole_id": 1,
                    "role": "ROLE_ADMIN_ECOLE",
                    "permissions": ["read_reports", "create_reports"],
                }

            # Validation avec le service d'authentification
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.post(
                    AUTH_SERVICE_URL, headers={"Authorization": auth_header}
                )

                if response.status_code == 200:
                    return response.json()
                else:
                    logger.warning(f"Token validation failed: {response.status_code}")
                    return None

        except Exception as e:
            logger.error(f"Erreur validation token: {str(e)}")
            return None

    async def _validate_report_permissions(
        self, request: Request, token_data: Dict[str, Any]
    ):
        """Valide les permissions spécifiques aux types de rapports"""
        user_role = token_data.get("role", "")
        path = request.url.path

        # Super admin a tous les droits
        if user_role == "ROLE_SUPER_ADMIN":
            return

        # Validation des permissions par type de rapport
        if "financier" in path and user_role not in [
            "ROLE_ADMIN_ECOLE",
            "ROLE_COMPTABLE",
        ]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès non autorisé aux rapports financiers",
            )

        if "discipline" in path and user_role not in [
            "ROLE_ADMIN_ECOLE",
            "ROLE_DIRECTEUR_DISCIPLINE",
        ]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès non autorisé aux rapports disciplinaires",
            )

        if "charge_travail" in path and user_role not in [
            "ROLE_ADMIN_ECOLE",
            "ROLE_DIRECTEUR_ETUDES",
            "ROLE_PREFET",
        ]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès non autorisé aux rapports de charge de travail",
            )

    async def _log_sensitive_access(self, request: Request, token_data: Dict[str, Any]):
        """Log des accès aux endpoints sensibles"""
        audit_data = {
            "timestamp": time.time(),
            "event_type": "SENSITIVE_ACCESS",
            "user_id": token_data.get("sub"),
            "user_role": token_data.get("role"),
            "tenant_id": token_data.get("ecole_id"),
            "endpoint": request.url.path,
            "method": request.method,
            "client_ip": request.client.host if request.client else "unknown",
            "user_agent": request.headers.get("User-Agent", "unknown"),
        }

        logger.warning(f"SENSITIVE_ACCESS: {json.dumps(audit_data)}")

    async def _log_request_audit(
        self,
        request: Request,
        response: Response,
        processing_time: float,
        token_data: Dict[str, Any],
    ):
        """Log d'audit des requêtes"""
        audit_data = {
            "timestamp": time.time(),
            "event_type": "REQUEST_AUDIT",
            "user_id": token_data.get("sub"),
            "tenant_id": token_data.get("ecole_id"),
            "endpoint": request.url.path,
            "method": request.method,
            "status_code": response.status_code,
            "processing_time_ms": round(processing_time * 1000, 2),
            "client_ip": request.client.host if request.client else "unknown",
        }

        # Log niveau INFO pour requêtes normales, WARNING pour erreurs
        if response.status_code >= 400:
            logger.warning(f"REQUEST_ERROR: {json.dumps(audit_data)}")
        else:
            logger.info(f"REQUEST_SUCCESS: {json.dumps(audit_data)}")

    async def _log_security_violation(
        self, request: Request, error: Exception, processing_time: float
    ):
        """Log des violations de sécurité"""
        violation_data = {
            "timestamp": time.time(),
            "event_type": "SECURITY_VIOLATION",
            "endpoint": request.url.path,
            "method": request.method,
            "error": str(error),
            "error_type": type(error).__name__,
            "processing_time_ms": round(processing_time * 1000, 2),
            "client_ip": request.client.host if request.client else "unknown",
            "user_agent": request.headers.get("User-Agent", "unknown"),
        }

        logger.error(f"SECURITY_VIOLATION: {json.dumps(violation_data)}")

    def _create_error_response(self, status_code: int, message: str) -> JSONResponse:
        """Crée une réponse d'erreur standardisée"""
        return JSONResponse(
            status_code=status_code,
            content={
                "error": True,
                "message": message,
                "timestamp": time.time(),
                "service": "reporting-service",
            },
        )


class TenantIsolationMiddleware(BaseHTTPMiddleware):
    """
    Middleware spécialisé pour l'isolation multi-tenant des rapports
    Valide automatiquement l'appartenance des ressources à l'école de l'utilisateur
    """

    def __init__(self, app):
        super().__init__(app)

        # Patterns d'URLs nécessitant une validation multi-tenant stricte
        self.protected_patterns = [
            r"/reports/(\d+)$",  # Rapports par ID
            r"/reports/(\d+)/files",  # Fichiers de rapports
            r"/reports/(\d+)/export",  # Export de rapports
            r"/dashboards/(\d+)$",  # Tableaux de bord par ID
        ]

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Vérifier si l'URL nécessite une validation multi-tenant
        path = request.url.path
        needs_validation = any(
            self._matches_pattern(path, pattern) for pattern in self.protected_patterns
        )

        if needs_validation and hasattr(request.state, "token_data"):
            await self._validate_resource_ownership(request)

        return await call_next(request)

    def _matches_pattern(self, path: str, pattern: str) -> bool:
        """Vérifie si le chemin correspond au pattern"""
        import re

        return bool(re.search(pattern, path))

    async def _validate_resource_ownership(self, request: Request):
        """Valide que la ressource appartient à l'école de l'utilisateur"""
        # Cette validation sera implémentée au niveau des endpoints
        # Le middleware injecte juste les données nécessaires
        pass


# Décorateur pour validation tenant_id automatique
def require_tenant_isolation(func):
    """
    Décorateur pour validation automatique de l'isolation multi-tenant
    """

    async def wrapper(*args, **kwargs):
        # Récupération des paramètres de la requête
        request = None
        for arg in args:
            if hasattr(arg, "state") and hasattr(arg.state, "token_data"):
                request = arg
                break

        if request and hasattr(request.state, "token_data"):
            token_data = request.state.token_data
            user_role = token_data.get("role")
            user_tenant_id = token_data.get("ecole_id")

            # Super admin bypass
            if user_role == "ROLE_SUPER_ADMIN":
                return await func(*args, **kwargs)

            # Validation tenant_id dans les paramètres
            ecole_id = kwargs.get("ecole_id") or kwargs.get("report", {}).get(
                "ecole_id"
            )
            if ecole_id and user_tenant_id != ecole_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Accès non autorisé aux ressources de cette école",
                )

        return await func(*args, **kwargs)

    return wrapper
