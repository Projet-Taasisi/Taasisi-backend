"""
Module de sécurité renforcée pour le service de comptabilité
Implémente une sécurité stricte pour les données financières sensibles
"""
import os
import jwt
import redis.asyncio as redis
import logging
import secrets
import hashlib
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from fastapi import HTTPException, Request, Response, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import asyncio
from dataclasses import dataclass

# Configuration du logger
logger = logging.getLogger("comptabilite-service.enhanced_security")

# Configuration JWT
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRATION_MINUTES = int(os.getenv("JWT_EXPIRATION_MINUTES", "30"))

# Configuration Redis pour sécurité
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/6")

# Configuration multi-tenant
TENANT_WHITELIST = os.getenv("TENANT_WHITELIST", "").split(",")
SUPER_ADMIN_ROLES = ["super_admin", "system"]

# Configuration login attempts
MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_LOCKOUT_MINUTES = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))

@dataclass
class SecurityConfig:
    """Configuration de sécurité pour le service comptabilité"""
    jwt_secret: str = JWT_SECRET_KEY
    jwt_algorithm: str = JWT_ALGORITHM
    redis_url: str = REDIS_URL
    max_login_attempts: int = MAX_LOGIN_ATTEMPTS
    lockout_minutes: int = LOGIN_LOCKOUT_MINUTES
    tenant_whitelist: List[str] = None
    
    def __post_init__(self):
        if self.tenant_whitelist is None:
            self.tenant_whitelist = TENANT_WHITELIST

class ComptabiliteTokenManager:
    """Gestionnaire de tokens JWT spécialisé pour la comptabilité"""
    
    def __init__(self, config: SecurityConfig = None):
        self.config = config or SecurityConfig()
        self.security = HTTPBearer()
        
    def generate_token(self, user_data: Dict[str, Any], tenant_id: str) -> str:
        """Génère un token JWT sécurisé pour les opérations comptables"""
        now = datetime.utcnow()
        payload = {
            "user_id": user_data.get("id"),
            "username": user_data.get("username"),
            "roles": user_data.get("roles", []),
            "tenant_id": tenant_id,
            "permissions": user_data.get("permissions", []),
            "iat": now,
            "exp": now + timedelta(minutes=JWT_EXPIRATION_MINUTES),
            "nbf": now,
            "iss": "comptabilite-service",
            "aud": "ecole-platform"
        }
        
        return jwt.encode(payload, self.config.jwt_secret, algorithm=self.config.jwt_algorithm)
    
    def validate_token_strict(self, token: str) -> Dict[str, Any]:
        """Validation stricte des tokens JWT pour les opérations financières"""
        try:
            # Décoder et valider le token
            payload = jwt.decode(
                token,
                self.config.jwt_secret,
                algorithms=[self.config.jwt_algorithm],
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "require": ["user_id", "username", "roles", "tenant_id", "exp", "iat", "nbf"]
                }
            )
            
            # Vérifications supplémentaires pour les données financières
            required_fields = ["user_id", "username", "roles", "tenant_id"]
            for field in required_fields:
                if field not in payload or not payload[field]:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail=f"Token invalide: champ {field} manquant ou vide"
                    )
            
            # Vérifier que l'utilisateur a des rôles appropriés pour la comptabilité
            user_roles = payload.get("roles", [])
            financial_roles = ["comptable", "prefet", "directeur", "admin", "super_admin"]
            
            if not any(role in financial_roles for role in user_roles):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Accès refusé: rôles insuffisants pour les opérations financières"
                )
            
            return payload
            
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expiré"
            )
        except jwt.InvalidTokenError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token invalide: {str(e)}"
            )
    
    # Alias pour compatibilité
    def validate_token(self, token: str) -> Dict[str, Any]:
        return self.validate_token_strict(token)

class ComptabiliteTenantValidator:
    """Validateur de tenant spécialisé pour les données financières"""
    
    def __init__(self, config: SecurityConfig = None):
        self.config = config or SecurityConfig()
    
    def validate_tenant_format(self, tenant_id: str) -> bool:
        """Valide le format du tenant_id"""
        if not tenant_id or not isinstance(tenant_id, str):
            return False
        
        # Format attendu: lettres, chiffres, tirets et underscores uniquement
        import re
        return bool(re.match(r'^[a-zA-Z0-9\-_]{3,50}$', tenant_id))
    
    def is_tenant_authorized(self, tenant_id: str) -> bool:
        """Vérifie si le tenant est autorisé à accéder aux données financières"""
        if not self.config.tenant_whitelist or not self.config.tenant_whitelist[0]:
            return True  # Pas de whitelist configurée
        
        return tenant_id in self.config.tenant_whitelist
    
    def validate_tenant_access(self, user_payload: Dict[str, Any], requested_tenant: str) -> bool:
        """Valide l'accès tenant pour les opérations financières"""
        user_tenant = user_payload.get("tenant_id")
        user_roles = user_payload.get("roles", [])
        
        # Super admin peut accéder à tous les tenants
        if any(role in SUPER_ADMIN_ROLES for role in user_roles):
            return True
        
        # Utilisateur normal ne peut accéder qu'à son tenant
        return user_tenant == requested_tenant

class ComptabiliteLoginAttemptTracker:
    """Suivi des tentatives de connexion pour les comptes financiers"""
    
    def __init__(self, config: SecurityConfig = None):
        self.config = config or SecurityConfig()
        self.redis_client: Optional[redis.Redis] = None
    
    async def init_redis(self):
        """Initialise la connexion Redis"""
        try:
            self.redis_client = redis.from_url(self.config.redis_url)
            await self.redis_client.ping()
            logger.info("Connexion Redis établie pour le suivi des tentatives de connexion")
        except Exception as e:
            logger.error(f"Erreur connexion Redis: {e}")
            self.redis_client = None
    
    async def close_redis(self):
        """Ferme la connexion Redis"""
        if self.redis_client:
            await self.redis_client.close()
    
    async def record_failed_attempt(self, username: str, ip_address: str) -> None:
        """Enregistre une tentative de connexion échouée"""
        if not self.redis_client:
            return
        
        try:
            # Clés pour le suivi
            user_key = f"comptabilite:login_attempts:user:{username}"
            ip_key = f"comptabilite:login_attempts:ip:{ip_address}"
            
            # Pipeline pour atomicité
            pipe = self.redis_client.pipeline()
            
            # Incrémenter les compteurs
            pipe.incr(user_key)
            pipe.incr(ip_key)
            
            # Définir l'expiration
            pipe.expire(user_key, self.config.lockout_minutes * 60)
            pipe.expire(ip_key, self.config.lockout_minutes * 60)
            
            await pipe.execute()
            
            logger.warning(f"Tentative de connexion échouée enregistrée - User: {username}, IP: {ip_address}")
            
        except Exception as e:
            logger.error(f"Erreur enregistrement tentative échouée: {e}")
    
    async def is_locked_out(self, username: str, ip_address: str) -> Tuple[bool, str]:
        """Vérifie si un utilisateur ou IP est verrouillé"""
        if not self.redis_client:
            return False, ""
        
        try:
            user_key = f"comptabilite:login_attempts:user:{username}"
            ip_key = f"comptabilite:login_attempts:ip:{ip_address}"
            
            user_attempts = await self.redis_client.get(user_key)
            ip_attempts = await self.redis_client.get(ip_key)
            
            user_count = int(user_attempts) if user_attempts else 0
            ip_count = int(ip_attempts) if ip_attempts else 0
            
            if user_count >= self.config.max_login_attempts:
                return True, f"Compte {username} verrouillé après {user_count} tentatives"
            
            if ip_count >= self.config.max_login_attempts * 2:  # Limite IP plus élevée
                return True, f"IP {ip_address} verrouillée après {ip_count} tentatives"
            
            return False, ""
            
        except Exception as e:
            logger.error(f"Erreur vérification verrouillage: {e}")
            return False, ""
    
    async def reset_attempts(self, username: str, ip_address: str) -> None:
        """Remet à zéro les tentatives après connexion réussie"""
        if not self.redis_client:
            return
        
        try:
            user_key = f"comptabilite:login_attempts:user:{username}"
            ip_key = f"comptabilite:login_attempts:ip:{ip_address}"
            
            await self.redis_client.delete(user_key, ip_key)
            logger.info(f"Tentatives remises à zéro pour {username} depuis {ip_address}")
            
        except Exception as e:
            logger.error(f"Erreur remise à zéro tentatives: {e}")

class ComptabiliteSecurityManager:
    """Gestionnaire de sécurité principal pour le service comptabilité"""
    
    def __init__(self, config: SecurityConfig = None):
        self.config = config or SecurityConfig()
        self.token_manager = ComptabiliteTokenManager(self.config)
        self.tenant_validator = ComptabiliteTenantValidator(self.config)
        self.login_tracker = ComptabiliteLoginAttemptTracker(self.config)
    
    async def init_security(self):
        """Initialise les composants de sécurité"""
        await self.login_tracker.init_redis()
        logger.info("Gestionnaire de sécurité comptabilité initialisé")
    
    async def close_security(self):
        """Ferme les connexions de sécurité"""
        await self.login_tracker.close_redis()
        logger.info("Gestionnaire de sécurité comptabilité fermé")
    
    async def validate_jwt_token(self, token: str) -> Dict[str, Any]:
        """Valide un token JWT"""
        return self.token_manager.validate_token_strict(token)
    
    async def validate_tenant_access(self, user_payload: Dict[str, Any], tenant_id: str) -> bool:
        """Valide l'accès tenant"""
        return self.tenant_validator.validate_tenant_access(user_payload, tenant_id)
    
    async def check_login_attempts(self, username: str, ip_address: str) -> Tuple[bool, str]:
        """Vérifie les tentatives de connexion"""
        return await self.login_tracker.is_locked_out(username, ip_address)
    
    async def record_failed_login(self, username: str, ip_address: str) -> None:
        """Enregistre une tentative de connexion échouée"""
        await self.login_tracker.record_failed_attempt(username, ip_address)
    
    async def record_successful_login(self, username: str, ip_address: str) -> None:
        """Enregistre une connexion réussie"""
        await self.login_tracker.reset_attempts(username, ip_address)
    
    def check_financial_permissions(self, user_payload: Dict[str, Any], operation: str) -> bool:
        """Vérifie les permissions pour les opérations financières"""
        user_roles = user_payload.get("roles", [])
        user_permissions = user_payload.get("permissions", [])
        
        # Matrice des permissions financières
        financial_permissions = {
            "create_invoice": ["comptable", "prefet"],
            "modify_invoice": ["comptable"],
            "delete_invoice": ["comptable"],
            "view_invoice": ["comptable", "prefet", "directeur", "admin"],
            "create_payment": ["comptable", "prefet"],
            "modify_payment": ["comptable"],
            "delete_payment": ["comptable"],
            "view_payment": ["comptable", "prefet", "directeur", "admin"],
            "view_financial_reports": ["comptable", "prefet", "directeur", "admin"],
            "manage_budgets": ["comptable", "prefet"],
        }
        
        required_roles = financial_permissions.get(operation, [])
        
        # Vérifier les rôles
        has_role = any(role in required_roles for role in user_roles)
        
        # Vérifier les permissions spécifiques
        has_permission = operation in user_permissions
        
        return has_role or has_permission

class ComptabiliteSecurityMiddleware:
    """Middleware de sécurité ASGI pour le service comptabilité"""
    
    def __init__(self, app):
        self.app = app
        self.security_manager = ComptabiliteSecurityManager()
        
        # Endpoints publics (pas d'authentification requise)
        self.public_endpoints = {
            "/", "/health", "/docs", "/redoc", "/openapi.json", "/api/test"
        }
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        request_path = scope["path"]
        
        # Laisser passer les endpoints publics
        if request_path in self.public_endpoints:
            await self.app(scope, receive, send)
            return
        
        # Créer un objet Request pour faciliter l'accès aux données
        from fastapi import Request
        request = Request(scope, receive)
        
        try:
            # Vérifier l'authentification
            auth_header = request.headers.get("authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                await self._send_error(send, 401, "Token d'authentification manquant")
                return
            
            token = auth_header.split(" ")[1]
            
            # Valider le token
            try:
                user_payload = await self.security_manager.validate_jwt_token(token)
            except HTTPException as e:
                await self._send_error(send, e.status_code, e.detail)
                return
            
            # Vérifier le tenant
            tenant_id = request.headers.get("x-tenant-id")
            if not tenant_id:
                await self._send_error(send, 400, "Header X-Tenant-ID manquant")
                return
            
            # Valider l'accès tenant
            if not await self.security_manager.validate_tenant_access(user_payload, tenant_id):
                await self._send_error(send, 403, "Accès tenant non autorisé")
                return
            
            # Ajouter les informations utilisateur au scope
            scope["user"] = user_payload
            scope["tenant_id"] = tenant_id
            
            # Créer une réponse wrapper pour ajouter les headers de sécurité
            async def send_wrapper(message):
                if message["type"] == "http.response.start":
                    headers = dict(message.get("headers", []))
                    
                    # Ajouter les headers de sécurité
                    security_headers = {
                        b"x-content-type-options": b"nosniff",
                        b"x-frame-options": b"DENY",
                        b"x-xss-protection": b"1; mode=block",
                        b"strict-transport-security": b"max-age=31536000; includeSubDomains",
                        b"content-security-policy": b"default-src 'self'; script-src 'self'",
                        b"referrer-policy": b"strict-origin-when-cross-origin",
                        b"cache-control": b"no-store, no-cache, must-revalidate, private"
                    }
                    
                    headers.update(security_headers)
                    message["headers"] = list(headers.items())
                
                await send(message)
            
            await self.app(scope, receive, send_wrapper)
            
        except Exception as e:
            logger.error(f"Erreur middleware sécurité comptabilité: {e}")
            await self._send_error(send, 500, "Erreur interne de sécurité")
    
    async def _send_error(self, send, status_code: int, detail: str):
        """Envoie une réponse d'erreur"""
        await send({
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                [b"content-type", b"application/json"],
                [b"x-content-type-options", b"nosniff"],
                [b"x-frame-options", b"DENY"],
            ]
        })
        
        body = json.dumps({"detail": detail}).encode()
        await send({
            "type": "http.response.body",
            "body": body
        })

# Instance globale du gestionnaire de sécurité
_security_manager: Optional[ComptabiliteSecurityManager] = None

async def get_security_manager() -> ComptabiliteSecurityManager:
    """Obtient l'instance globale du gestionnaire de sécurité"""
    global _security_manager
    if _security_manager is None:
        _security_manager = ComptabiliteSecurityManager()
        await _security_manager.init_security()
    return _security_manager

async def cleanup_security_manager():
    """Nettoie l'instance globale du gestionnaire de sécurité"""
    global _security_manager
    if _security_manager:
        await _security_manager.close_security()
        _security_manager = None
