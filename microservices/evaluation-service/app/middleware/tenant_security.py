"""
Middleware de sécurité multi-tenant pour evaluation-service.

Ce middleware assure l'isolation complète des données entre écoles en :
1. Validant le header X-Tenant-ID
2. Vérifiant que l'utilisateur authentifié appartient au tenant
3. Rejetant les requêtes non autorisées
"""
import logging
from typing import Optional
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
import jwt
from app.core.config import settings

logger = logging.getLogger(__name__)

class TenantSecurityMiddleware:
    """Middleware de sécurité multi-tenant."""
    
    def __init__(self, app):
        self.app = app
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        request = Request(scope, receive)
        
        # Exclure les endpoints publics
        if self._is_public_endpoint(request.url.path):
            await self.app(scope, receive, send)
            return
        
        try:
            # 1. Extraire et valider le tenant_id
            tenant_id = self._extract_tenant_id(request)
            
            # 2. Extraire et valider le token JWT
            token_payload = self._extract_token(request)
            
            # 3. Vérifier que l'utilisateur appartient au tenant
            self._validate_tenant_access(token_payload, tenant_id)
            
            # 4. Ajouter les informations au scope pour les endpoints
            scope["tenant_id"] = tenant_id
            scope["user_payload"] = token_payload
            
            await self.app(scope, receive, send)
            
        except HTTPException as e:
            logger.warning(
                f"Tenant security violation: {e.detail}",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "client_ip": request.client.host,
                    "headers": dict(request.headers)
                }
            )
            response = JSONResponse(
                status_code=e.status_code,
                content={"detail": e.detail}
            )
            await response(scope, receive, send)
        except Exception as e:
            logger.error(f"Tenant middleware error: {str(e)}")
            response = JSONResponse(
                status_code=500,
                content={"detail": "Erreur interne du serveur"}
            )
            await response(scope, receive, send)
    
    def _is_public_endpoint(self, path: str) -> bool:
        """Vérifie si l'endpoint est public (pas de sécurité tenant)."""
        public_paths = [
            "/",
            "/health",
            "/metrics", 
            "/docs",
            "/openapi.json",
            "/redoc"
        ]
        return any(path.startswith(public_path) for public_path in public_paths)
    
    def _extract_tenant_id(self, request: Request) -> str:
        """Extrait et valide le tenant_id du header X-Tenant-ID."""
        tenant_id = request.headers.get("X-Tenant-ID")
        
        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Header X-Tenant-ID requis"
            )
        
        # Validation format tenant_id (doit être un entier pour ecole_id)
        try:
            int(tenant_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="X-Tenant-ID doit être un ID d'école valide"
            )
        
        return tenant_id
    
    def _extract_token(self, request: Request) -> dict:
        """Extrait et valide le token JWT."""
        auth_header = request.headers.get("Authorization")
        
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token d'authentification requis",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        token = auth_header.split(" ")[1]
        
        try:
            payload = jwt.decode(
                token, 
                settings.SECRET_KEY, 
                algorithms=[settings.ALGORITHM]
            )
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expiré",
                headers={"WWW-Authenticate": "Bearer"}
            )
        except jwt.JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token invalide",
                headers={"WWW-Authenticate": "Bearer"}
            )
    
    def _validate_tenant_access(self, token_payload: dict, tenant_id: str) -> None:
        """Vérifie que l'utilisateur a accès au tenant demandé."""
        user_ecole_id = token_payload.get("ecole_id")
        user_role = token_payload.get("role")
        
        # Les super admins peuvent accéder à tous les tenants
        if user_role == "SUPER_ADMIN":
            return
        
        # Pour les autres utilisateurs, vérifier l'appartenance à l'école
        if not user_ecole_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Utilisateur sans école assignée"
            )
        
        if str(user_ecole_id) != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé à l'école {tenant_id}"
            )


def get_current_tenant_id(request: Request) -> str:
    """Récupère le tenant_id validé depuis le scope."""
    return request.scope.get("tenant_id")


def get_current_user_payload(request: Request) -> dict:
    """Récupère le payload utilisateur validé depuis le scope."""
    return request.scope.get("user_payload", {})


def ensure_tenant_isolation(ecole_id: int, request: Request) -> None:
    """
    Assure que l'ecole_id demandé correspond au tenant autorisé.
    À utiliser dans les endpoints pour double vérification.
    """
    tenant_id = get_current_tenant_id(request)
    
    if str(ecole_id) != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès refusé : école non autorisée"
        )
