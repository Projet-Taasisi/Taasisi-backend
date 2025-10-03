"""
Middleware de sécurité pour evaluation-service
Assure l'isolation multi-tenant stricte et l'authentification JWT systématique
"""
import logging
from typing import Callable, Dict, Any, Optional
from fastapi import Request, Response, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import time
import httpx
import os

logger = logging.getLogger("evaluation-service.security")

# Configuration
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8001/api/auth/verify")
security = HTTPBearer()

class SecurityMiddleware(BaseHTTPMiddleware):
    """
    Middleware de sécurité multi-tenant pour evaluation-service
    - Validation JWT systématique
    - Extraction et validation tenant_id
    - Audit trail des accès
    - Protection contre les accès cross-tenant
    """
    
    def __init__(self, app):
        super().__init__(app)
        self.excluded_paths = {
            "/",
            "/health",
            "/docs",
            "/redoc",
            "/openapi.json"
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
                    "Token JWT manquant ou invalide",
                    status.HTTP_401_UNAUTHORIZED
                )
            
            # 2. Extraction et validation tenant_id
            tenant_id = await self._extract_and_validate_tenant_id(request, token_data)
            if not tenant_id:
                return self._create_error_response(
                    "Tenant ID manquant ou invalide",
                    status.HTTP_403_FORBIDDEN
                )
            
            # 3. Injection des données de sécurité dans la requête
            request.state.current_user = token_data
            request.state.tenant_id = tenant_id
            request.state.user_id = token_data.get("user_id")
            request.state.user_roles = token_data.get("roles", [])
            request.state.ecole_id = token_data.get("ecole_id")
            
            # 4. Audit trail de l'accès
            await self._log_access_attempt(request, token_data, tenant_id)
            
            # 5. Exécution de la requête
            response = await call_next(request)
            
            # 6. Audit trail de la réponse
            processing_time = time.time() - start_time
            await self._log_access_success(request, response, processing_time)
            
            return response
            
        except HTTPException as e:
            await self._log_security_violation(request, str(e))
            return self._create_error_response(e.detail, e.status_code)
        except Exception as e:
            logger.error(f"Erreur de sécurité inattendue: {e}")
            await self._log_security_violation(request, f"Erreur inattendue: {e}")
            return self._create_error_response(
                "Erreur de sécurité interne",
                status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    async def _validate_jwt_token(self, request: Request) -> Optional[Dict[str, Any]]:
        """Valide le token JWT avec auth-service"""
        try:
            # Extraction du token depuis l'en-tête Authorization
            auth_header = request.headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                return None
            
            token = auth_header.split(" ")[1]
            
            # Validation avec auth-service
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    AUTH_SERVICE_URL,
                    json={"token": token},
                    timeout=5.0
                )
                
                if response.status_code == 200:
                    return response.json()
                else:
                    logger.warning(f"Token invalide: {response.status_code}")
                    return None
                    
        except Exception as e:
            logger.error(f"Erreur validation JWT: {e}")
            return None
    
    async def _extract_and_validate_tenant_id(
        self, 
        request: Request, 
        token_data: Dict[str, Any]
    ) -> Optional[str]:
        """Extrait et valide le tenant_id"""
        try:
            # Priorité 1: tenant_id depuis le token JWT
            tenant_id = token_data.get("tenant_id") or token_data.get("ecole_id")
            
            # Priorité 2: tenant_id depuis l'en-tête X-Tenant-ID
            if not tenant_id:
                tenant_id = request.headers.get("X-Tenant-ID")
            
            # Validation du tenant_id
            if not tenant_id:
                logger.warning("Tenant ID manquant dans token et en-têtes")
                return None
            
            # Conversion en string pour cohérence
            tenant_id = str(tenant_id)
            
            # Validation format (doit être un entier positif)
            try:
                int(tenant_id)
            except ValueError:
                logger.warning(f"Format tenant_id invalide: {tenant_id}")
                return None
            
            return tenant_id
            
        except Exception as e:
            logger.error(f"Erreur extraction tenant_id: {e}")
            return None
    
    async def _log_access_attempt(
        self, 
        request: Request, 
        token_data: Dict[str, Any], 
        tenant_id: str
    ):
        """Log les tentatives d'accès pour audit trail"""
        try:
            logger.info(
                f"SECURITY_ACCESS - "
                f"User: {token_data.get('user_id')} - "
                f"Tenant: {tenant_id} - "
                f"Method: {request.method} - "
                f"Path: {request.url.path} - "
                f"IP: {request.client.host if request.client else 'unknown'} - "
                f"Roles: {token_data.get('roles', [])}"
            )
        except Exception as e:
            logger.error(f"Erreur log access attempt: {e}")
    
    async def _log_access_success(
        self, 
        request: Request, 
        response: Response, 
        processing_time: float
    ):
        """Log les accès réussis"""
        try:
            logger.info(
                f"SECURITY_SUCCESS - "
                f"User: {getattr(request.state, 'user_id', 'unknown')} - "
                f"Tenant: {getattr(request.state, 'tenant_id', 'unknown')} - "
                f"Method: {request.method} - "
                f"Path: {request.url.path} - "
                f"Status: {response.status_code} - "
                f"Time: {processing_time:.3f}s"
            )
        except Exception as e:
            logger.error(f"Erreur log access success: {e}")
    
    async def _log_security_violation(self, request: Request, error_message: str):
        """Log les violations de sécurité"""
        try:
            logger.warning(
                f"SECURITY_VIOLATION - "
                f"Method: {request.method} - "
                f"Path: {request.url.path} - "
                f"IP: {request.client.host if request.client else 'unknown'} - "
                f"Error: {error_message}"
            )
        except Exception as e:
            logger.error(f"Erreur log security violation: {e}")
    
    def _create_error_response(self, message: str, status_code: int) -> JSONResponse:
        """Crée une réponse d'erreur standardisée"""
        return JSONResponse(
            status_code=status_code,
            content={
                "detail": message,
                "type": "security_error",
                "timestamp": time.time()
            }
        )


class TenantIsolationMiddleware(BaseHTTPMiddleware):
    """
    Middleware spécialisé pour l'isolation multi-tenant
    Injecte automatiquement les filtres tenant_id dans les requêtes SQL
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Vérifier que le tenant_id est présent
        tenant_id = getattr(request.state, 'tenant_id', None)
        
        if tenant_id and request.url.path.startswith('/api/'):
            # Injection du tenant_id pour les requêtes API
            request.state.sql_filters = {
                'tenant_id': tenant_id
            }
        
        return await call_next(request)


# Fonctions utilitaires pour les endpoints
def get_current_user(request: Request) -> Dict[str, Any]:
    """Récupère l'utilisateur actuel depuis le middleware"""
    if not hasattr(request.state, 'current_user'):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utilisateur non authentifié"
        )
    return request.state.current_user


def get_tenant_id(request: Request) -> str:
    """Récupère le tenant_id depuis le middleware"""
    if not hasattr(request.state, 'tenant_id'):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant"
        )
    return request.state.tenant_id


def require_roles(required_roles: list):
    """Décorateur pour vérifier les rôles requis"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Récupérer la requête depuis les arguments
            request = None
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            
            if not request:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Impossible de vérifier les rôles"
                )
            
            user_roles = getattr(request.state, 'user_roles', [])
            
            if not any(role in user_roles for role in required_roles):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Rôles requis: {required_roles}. Rôles utilisateur: {user_roles}"
                )
            
            return await func(*args, **kwargs)
        return wrapper
    return decorator


def ensure_tenant_isolation(model_class, tenant_id: str):
    """Assure l'isolation multi-tenant pour un modèle"""
    def add_tenant_filter(query):
        if hasattr(model_class, 'tenant_id'):
            return query.where(model_class.tenant_id == tenant_id)
        elif hasattr(model_class, 'ecole_id'):
            return query.where(model_class.ecole_id == tenant_id)
        else:
            logger.warning(f"Modèle {model_class.__name__} sans champ tenant_id/ecole_id")
            return query
    
    return add_tenant_filter
