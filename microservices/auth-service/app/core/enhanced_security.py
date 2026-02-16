"""
Module de sécurité renforcé pour le service auth
Authentification JWT stricte, validation multi-tenant et contrôle d'accès avancé
"""

import jwt
import logging
import hashlib
import secrets
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Set
from fastapi import HTTPException, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os
from dotenv import load_dotenv
from app.core.config import settings
from app.core.cache import get_redis

load_dotenv()

logger = logging.getLogger(__name__)

# Configuration sécurisée
JWT_SECRET = settings.JWT_SECRET_KEY
JWT_ALGORITHM = settings.JWT_ALGORITHM
TENANT_WHITELIST = set(os.getenv("TENANT_WHITELIST", "public,1,2,3").split(","))
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/3")

# Rate limiting pour auth
MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_LOCKOUT_MINUTES = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))

security = HTTPBearer()


class AuthSecurityError(Exception):
    """Exception personnalisée pour les erreurs de sécurité d'authentification"""

    pass


class TokenManager:
    """Gestionnaire de tokens JWT sécurisé"""

    @staticmethod
    def generate_secure_token(
        payload: Dict[str, Any], expires_delta: Optional[timedelta] = None
    ) -> str:
        """
        Génère un token JWT sécurisé avec validation stricte

        Args:
            payload: Données à inclure dans le token
            expires_delta: Durée de validité du token

        Returns:
            Token JWT signé
        """
        to_encode = payload.copy()

        # Ajouter timestamp et expiration
        now = datetime.now(timezone.utc)
        to_encode.update(
            {
                "iat": now.timestamp(),
                "nbf": now.timestamp(),  # Not before
                "jti": secrets.token_urlsafe(16),  # JWT ID unique
            }
        )

        if expires_delta:
            expire = now + expires_delta
        else:
            expire = now + timedelta(minutes=60)

        to_encode["exp"] = expire.timestamp()

        # Validation des claims requis
        required_claims = ["user_id", "username", "roles"]
        for claim in required_claims:
            if claim not in to_encode:
                raise AuthSecurityError(f"Claim requis manquant: {claim}")

        return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

    @staticmethod
    def validate_token(token: str) -> Dict[str, Any]:
        """Alias pour validate_token_strict"""
        return TokenManager.validate_token_strict(token)

    @staticmethod
    def validate_token_strict(token: str) -> Dict[str, Any]:
        """
        Valide un token JWT de manière stricte

        Args:
            token: Token JWT à valider

        Returns:
            Dict contenant les claims du token

        Raises:
            AuthSecurityError: Si le token est invalide
        """
        try:
            # Décoder avec validation stricte
            payload = jwt.decode(
                token,
                JWT_SECRET,
                algorithms=[JWT_ALGORITHM],
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "require": ["exp", "iat", "nbf", "user_id", "username", "roles"],
                },
            )

            # Vérifications supplémentaires
            current_time = datetime.now(timezone.utc).timestamp()

            if payload.get("exp", 0) < current_time:
                raise AuthSecurityError("Token expiré")

            if payload.get("nbf", 0) > current_time:
                raise AuthSecurityError("Token pas encore valide")

            # Vérifier la présence des claims critiques
            required_claims = ["user_id", "username", "roles"]
            for claim in required_claims:
                if not payload.get(claim):
                    raise AuthSecurityError(f"Claim critique manquant: {claim}")

            return payload

        except jwt.ExpiredSignatureError:
            raise AuthSecurityError("Token expiré")
        except jwt.InvalidTokenError as e:
            raise AuthSecurityError(f"Token invalide: {str(e)}")
        except Exception as e:
            raise AuthSecurityError(f"Erreur validation token: {str(e)}")


class TenantValidator:
    """Validateur d'isolation multi-tenant"""

    @staticmethod
    def validate_tenant_access(token_data: Dict[str, Any]) -> str:
        """
        Valide l'accès tenant depuis le token JWT

        Args:
            token_data: Données décodées du token

        Returns:
            tenant_id validé

        Raises:
            AuthSecurityError: Si l'accès tenant est invalide
        """
        # Extraire tenant_id depuis différents claims possibles
        tenant_id = (
            token_data.get("tenant_id")
            or token_data.get("ecole_id")
            or token_data.get("school_id")
            or "public"  # Fallback pour compatibilité
        )

        tenant_id = str(tenant_id)

        # Vérifier contre la whitelist
        if tenant_id not in TENANT_WHITELIST:
            raise AuthSecurityError(f"Accès refusé pour le tenant: {tenant_id}")

        return tenant_id

    @staticmethod
    def check_cross_tenant_access(user_tenant: str, requested_tenant: str) -> bool:
        """
        Vérifie si l'utilisateur peut accéder à un autre tenant

        Args:
            user_tenant: Tenant de l'utilisateur
            requested_tenant: Tenant demandé

        Returns:
            True si l'accès est autorisé
        """
        # Seuls les super_admin peuvent accéder à tous les tenants
        return user_tenant == requested_tenant or user_tenant == "public"


class EnhancedSecurityManager:
    """Gestionnaire de sécurité renforcée pour l'authentification"""

    def __init__(self):
        self.token_manager = TokenManager()
        self.tenant_validator = TenantValidator()
        self.login_tracker = LoginAttemptTracker()

    async def validate_jwt_token(self, token: str) -> Dict[str, Any]:
        """Valide un token JWT avec vérifications strictes"""
        return self.token_manager.validate_token(token)

    async def validate_tenant_access(
        self, user_payload: Dict[str, Any], tenant_id: str
    ) -> bool:
        """Valide l'accès tenant pour un utilisateur"""
        try:
            user_tenant = user_payload.get("tenant_id") or user_payload.get(
                "ecole_id", ""
            )

            # Super admin peut accéder à tous les tenants
            if "SUPERADMIN" in user_payload.get("roles", []):
                return True

            # Vérifier que l'utilisateur appartient au tenant demandé
            return user_tenant == tenant_id

        except Exception as e:
            logger.error(f"Erreur validation tenant: {e}")
            return False

    async def track_login_attempt(
        self, username: str, ip_address: str, success: bool
    ) -> bool:
        """Suit les tentatives de connexion et applique le verrouillage"""
        return await self.login_tracker.track_attempt(username, ip_address, success)

    async def check_permission(
        self, user_payload: Dict[str, Any], required_role: str
    ) -> bool:
        """Vérifie les permissions basées sur les rôles"""
        user_roles = user_payload.get("roles", [])

        # Hiérarchie des rôles
        role_hierarchy = {
            "ELEVE": 1,
            "PARENT": 2,
            "ENSEIGNANT": 3,
            "TITULAIRE": 4,
            "PREFET": 5,
            "DIRECTEUR_ETUDES": 6,
            "DIRECTEUR_DISCIPLINE": 7,
            "SECRETAIRE": 8,
            "COMPTABLE": 9,
            "DIRECTEUR": 10,
            "ADMIN_ECOLE": 11,
            "SUPERADMIN": 12,
        }

        required_level = role_hierarchy.get(required_role, 0)
        user_max_level = max(
            [role_hierarchy.get(role, 0) for role in user_roles], default=0
        )

        return user_max_level >= required_level


class LoginAttemptTracker:
    """Gestionnaire des tentatives de connexion"""

    @staticmethod
    def get_attempt_key(identifier: str) -> str:
        """Génère une clé Redis pour les tentatives de connexion"""
        # Hasher l'identifiant pour la confidentialité
        hashed = hashlib.sha256(identifier.encode()).hexdigest()[:16]
        return f"auth:attempts:{hashed}"

    @staticmethod
    async def is_locked_out(identifier: str) -> bool:
        """Vérifie si un utilisateur est verrouillé"""
        r = get_redis()
        if not r:
            return False

        try:
            key = LoginAttemptTracker.get_attempt_key(identifier)
            attempts = await r.get(key)

            if attempts and int(attempts) >= MAX_LOGIN_ATTEMPTS:
                return True

            return False

        except Exception as e:
            logger.error(f"Erreur vérification lockout: {e}")
            return False

    @staticmethod
    async def record_failed_attempt(identifier: str) -> int:
        """Enregistre une tentative de connexion échouée"""
        r = get_redis()
        if not r:
            return 0

        try:
            key = LoginAttemptTracker.get_attempt_key(identifier)

            # Incrémenter le compteur
            attempts = await r.incr(key)

            # Définir l'expiration lors de la première tentative
            if attempts == 1:
                await r.expire(key, LOGIN_LOCKOUT_MINUTES * 60)

            return attempts

        except Exception as e:
            logger.error(f"Erreur enregistrement tentative: {e}")
            return 0

    @staticmethod
    async def clear_attempts(identifier: str) -> bool:
        """Efface les tentatives de connexion après succès"""
        r = get_redis()
        if not r:
            return True

        try:
            key = LoginAttemptTracker.get_attempt_key(identifier)
            await r.delete(key)
            return True

        except Exception as e:
            logger.error(f"Erreur effacement tentatives: {e}")
            return False

    async def track_attempt(
        self, username: str, ip_address: str, success: bool
    ) -> bool:
        """Suit une tentative de connexion"""
        identifier = f"{username}:{ip_address}"

        # Vérifier si déjà verrouillé
        if await self.is_locked_out(identifier):
            logger.warning(
                f"Tentative de connexion bloquée pour {username} depuis {ip_address}"
            )
            return False

        if success:
            # Effacer les tentatives en cas de succès
            await self.clear_attempts(identifier)
            return True
        else:
            # Enregistrer l'échec
            attempts = await self.record_failed_attempt(identifier)
            if attempts >= MAX_LOGIN_ATTEMPTS:
                logger.warning(
                    f"Utilisateur {username} verrouillé après {attempts} tentatives"
                )
            return True


class RolePermissionManager:
    """Gestionnaire des rôles et permissions"""

    ROLE_HIERARCHY = {
        "super_admin": 100,
        "admin": 80,
        "directeur_etudes": 60,
        "directeur_discipline": 60,
        "enseignant": 40,
        "secretaire": 30,
        "parent": 20,
        "eleve": 10,
    }

    @staticmethod
    def check_role_permissions(
        user_roles: List[str], required_roles: List[str]
    ) -> bool:
        """
        Vérifie les permissions basées sur les rôles avec hiérarchie

        Args:
            user_roles: Rôles de l'utilisateur
            required_roles: Rôles requis

        Returns:
            True si l'utilisateur a les permissions
        """
        if not user_roles:
            return False

        # Obtenir le niveau maximum de l'utilisateur
        user_max_level = max(
            (RolePermissionManager.ROLE_HIERARCHY.get(role, 0) for role in user_roles),
            default=0,
        )

        # Obtenir le niveau minimum requis
        required_min_level = min(
            (
                RolePermissionManager.ROLE_HIERARCHY.get(role, 100)
                for role in required_roles
            ),
            default=100,
        )

        return user_max_level >= required_min_level

    @staticmethod
    def can_manage_user(manager_roles: List[str], target_roles: List[str]) -> bool:
        """
        Vérifie si un utilisateur peut gérer un autre utilisateur

        Args:
            manager_roles: Rôles du gestionnaire
            target_roles: Rôles de l'utilisateur cible

        Returns:
            True si la gestion est autorisée
        """
        manager_level = max(
            (
                RolePermissionManager.ROLE_HIERARCHY.get(role, 0)
                for role in manager_roles
            ),
            default=0,
        )

        target_level = max(
            (
                RolePermissionManager.ROLE_HIERARCHY.get(role, 0)
                for role in target_roles
            ),
            default=0,
        )

        # Un gestionnaire doit avoir un niveau supérieur
        return manager_level > target_level


async def verify_auth_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> Dict[str, Any]:
    """
    Dépendance FastAPI pour vérifier les tokens JWT d'authentification

    Args:
        credentials: Credentials HTTP Bearer

    Returns:
        Données du token validé

    Raises:
        HTTPException: Si la validation échoue
    """
    try:
        token_data = TokenManager.validate_token_strict(credentials.credentials)
        tenant_id = TenantValidator.validate_tenant_access(token_data)

        # Ajouter tenant_id validé aux données
        token_data["validated_tenant_id"] = tenant_id

        return token_data

    except AuthSecurityError as e:
        logger.warning(f"Échec validation token auth: {str(e)}")
        raise HTTPException(
            status_code=401,
            detail=f"Authentification échouée: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        logger.error(f"Erreur inattendue validation token auth: {str(e)}")
        raise HTTPException(status_code=500, detail="Erreur interne de validation")


def require_auth_roles(required_roles: List[str]):
    """
    Décorateur pour exiger des rôles spécifiques dans le service auth

    Args:
        required_roles: Liste des rôles requis

    Returns:
        Décorateur de fonction
    """

    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Récupérer token_data depuis les kwargs
            token_data = kwargs.get("current_user")
            if not token_data:
                raise HTTPException(
                    status_code=401, detail="Token d'authentification requis"
                )

            user_roles = token_data.get("roles", [])
            if not RolePermissionManager.check_role_permissions(
                user_roles, required_roles
            ):
                raise HTTPException(
                    status_code=403,
                    detail=f"Permissions insuffisantes. Rôles requis: {required_roles}",
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


class EnhancedSecurityMiddleware:
    """Middleware de sécurité renforcée pour l'authentification"""

    def __init__(self, app):
        self.app = app
        self.security_manager = EnhancedSecurityManager()

    async def __call__(self, scope, receive, send):
        """Traite les requêtes avec validation de sécurité"""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)

        # Endpoints publics qui ne nécessitent pas d'authentification
        # Note: Le Gateway retire le préfixe /api sans que le service le sache.
        # Le service est monté à la racine maintenant.
        public_endpoints = {
            "/",
            "/health",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/debug-auth",  # Debug
            "/login",
            "/register",
            "/connexion/mot-de-passe",
            "/connexion/mot-de-passe/",
            "/inscrire",
            "/jeton/actualiser",
            "/deconnexion",
            # Endpoints de monitoring internes (communication inter-services)
            "/monitoring/active-users",
            "/v1/monitoring/active-users",
        }

        path = request.url.path

        # Ajouter les headers de sécurité
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = dict(message.get("headers", []))

                # Headers de sécurité
                security_headers = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"x-xss-protection": b"1; mode=block",
                    b"strict-transport-security": b"max-age=31536000; includeSubDomains",
                    b"content-security-policy": b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"permissions-policy": b"geolocation=(), microphone=(), camera=()",
                }

                headers.update(security_headers)
                message["headers"] = list(headers.items())

            await send(message)

        # Vérifier si l'endpoint nécessite une authentification
        if path in public_endpoints or path.startswith("/static"):
            await self.app(scope, receive, send_wrapper)
            return

        try:
            # Validation JWT et tenant pour les endpoints protégés
            auth_header = request.headers.get("authorization")
            tenant_id = request.headers.get("x-tenant-id")

            if not auth_header:
                response = {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [[b"content-type", b"application/json"]],
                }
                await send_wrapper(response)
                await send(
                    {
                        "type": "http.response.body",
                        "body": b'{"detail":"Token manquant"}',
                    }
                )
                return

            if not tenant_id:
                # Exempter les routes SuperAdmin de la vérification X-Tenant-ID
                # Les SuperAdmins opèrent au niveau global et n'ont pas de tenant spécifique
                is_superadmin_route = (
                    "/superadmin" in path
                    or "/api/v1/superadmin" in path
                    or "/api/auth/api/v1/superadmin" in path
                )

                if not is_superadmin_route:
                    response = {
                        "type": "http.response.start",
                        "status": 400,
                        "headers": [[b"content-type", b"application/json"]],
                    }
                    await send_wrapper(response)
                    await send(
                        {
                            "type": "http.response.body",
                            "body": b'{"detail":"X-Tenant-ID missing"}',
                        }
                    )
                    return

            # Extraire et valider le token
            try:
                token = (
                    auth_header.split(" ")[1]
                    if auth_header.startswith("Bearer ")
                    else None
                )
                if not token:
                    raise AuthSecurityError("Format Authorization invalide")

                # Valider le token JWT
                payload = await self.security_manager.validate_jwt_token(token)

                # Valider l'accès tenant (sauf pour les routes SuperAdmin)
                is_superadmin_route = (
                    "/superadmin" in path
                    or "/api/v1/superadmin" in path
                    or "/api/auth/api/v1/superadmin" in path
                )

                # Ne pas valider l'accès tenant pour les routes SuperAdmin
                if not is_superadmin_route and tenant_id:
                    if not await self.security_manager.validate_tenant_access(
                        payload, tenant_id
                    ):
                        response = {
                            "type": "http.response.start",
                            "status": 403,
                            "headers": [[b"content-type", b"application/json"]],
                        }
                        await send_wrapper(response)
                        await send(
                            {
                                "type": "http.response.body",
                                "body": b'{"detail":"Access denied for this tenant"}',
                            }
                        )
                        return

                # Ajouter les informations utilisateur au scope
                scope["user"] = payload
                scope["tenant_id"] = tenant_id

            except AuthSecurityError as e:
                logger.error(
                    f"DEBUG AUTH: Echec validation token pour {path}: {str(e)}"
                )
                # Log partially the token to help debug
                if auth_header:
                    logger.error(f"DEBUG AUTH: Header: {auth_header[:20]}...")
                response = {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [[b"content-type", b"application/json"]],
                }
                await send_wrapper(response)
                await send(
                    {
                        "type": "http.response.body",
                        "body": f'{{"detail":"{str(e)}"}}'.encode(),
                    }
                )
                return

            except Exception as e:
                logger.error(f"Erreur validation sécurité: {e}")
                response = {
                    "type": "http.response.start",
                    "status": 500,
                    "headers": [[b"content-type", b"application/json"]],
                }
                await send_wrapper(response)
                await send(
                    {
                        "type": "http.response.body",
                        "body": b'{"detail":"Internal security error"}',
                    }
                )
                return

        except Exception as e:
            logger.error(f"Erreur middleware sécurité: {e}")
            response = {
                "type": "http.response.start",
                "status": 500,
                "headers": [[b"content-type", b"application/json"]],
            }
            await send_wrapper(response)
            await send(
                {
                    "type": "http.response.body",
                    "body": b'{"detail":"Middleware error"}',
                }
            )
            return

        # Continuer vers l'application
        await self.app(scope, receive, send_wrapper)
