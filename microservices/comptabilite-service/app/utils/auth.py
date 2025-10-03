"""
Utilitaires d'authentification pour le service de comptabilité
"""
import os
import httpx
import logging
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, List, Optional, Callable, Any
from datetime import datetime
from app.utils.security import log_security_event, audit_operation

# Configuration du logger
logger = logging.getLogger("comptabilite-service.auth")

# Configuration de la sécurité pour l'authentification par JWT
security = HTTPBearer()

# URL du service d'authentification
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8001/api/auth/verify")

# Définition des rôles liés à la comptabilité
COMPTABLE_ROLE = "comptable"
DIRECTEUR_ROLE = "directeur"
DIRECTEUR_ETUDES_ROLE = "directeur_etudes"
DIRECTEUR_DISCIPLINE_ROLE = "directeur_discipline"
PREFET_ROLE = "prefet"
SECRETAIRE_ROLE = "secretaire"
TITULAIRE_ROLE = "titulaire"
ENSEIGNANT_ROLE = "enseignant"
ADMIN_ROLE = "admin"
SUPER_ADMIN_ROLE = "super_admin"

# Constantes pour les accès
ACCES_COMPLET = "complet"  # Lecture et écriture
ACCES_MODIFICATION = "modification"  # Lecture et modification (pas de création ni suppression)
ACCES_LECTURE = "lecture"  # Lecture seule
ACCES_STATS = "statistiques"  # Accès aux statistiques uniquement
ACCES_STATUT = "statut"  # Accès au statut de paiement (oui/non)
ACCES_REFUS = "refus"  # Aucun accès

# Matrice des accès par rôle et type de ressource
# Format: {role: {ressource: niveau_acces}}
MATRICE_ACCES = {
    # Comptable - accès complet à toute la comptabilité
    COMPTABLE_ROLE: {
        "categories_frais": ACCES_COMPLET,
        "configurations_frais": ACCES_COMPLET,
        "factures": ACCES_COMPLET,
        "paiements": ACCES_COMPLET,
        "reductions": ACCES_COMPLET,
        "rapports": ACCES_COMPLET,
        "parametrage": ACCES_COMPLET,
        "journal_financier": ACCES_COMPLET,
        "budgets": ACCES_COMPLET
    },

    # Préfet - accès en lecture à tout, modification de certains éléments
    PREFET_ROLE: {
        "categories_frais": ACCES_LECTURE,
        "configurations_frais": ACCES_LECTURE,
        "factures": ACCES_LECTURE,
        "paiements": ACCES_LECTURE,
        "reductions": ACCES_MODIFICATION,  # Peut approuver des réductions
        "rapports": ACCES_COMPLET,
        "parametrage": ACCES_LECTURE,
        "journal_financier": ACCES_LECTURE,
        "budgets": ACCES_COMPLET  # Gère le budget de l'école
    },

    # Directeur - accès en lecture principalement
    DIRECTEUR_ROLE: {
        "categories_frais": ACCES_LECTURE,
        "configurations_frais": ACCES_LECTURE,
        "factures": ACCES_LECTURE,
        "paiements": ACCES_LECTURE,
        "reductions": ACCES_LECTURE,
        "rapports": ACCES_COMPLET,
        "parametrage": ACCES_LECTURE,
        "journal_financier": ACCES_LECTURE,
        "budgets": ACCES_LECTURE
    },

    # Directeur des études - accès limité aux statuts de paiement
    DIRECTEUR_ETUDES_ROLE: {
        "categories_frais": ACCES_LECTURE,
        "configurations_frais": ACCES_LECTURE,
        "factures": ACCES_STATS,  # Voir les statistiques uniquement
        "paiements": ACCES_REFUS,
        "reductions": ACCES_LECTURE,
        "rapports": ACCES_STATS,
        "parametrage": ACCES_REFUS,
        "journal_financier": ACCES_REFUS,
        "budgets": ACCES_REFUS
    },

    # Secrétaire - consultation limitée
    SECRETAIRE_ROLE: {
        "categories_frais": ACCES_LECTURE,
        "configurations_frais": ACCES_LECTURE,
        "factures": ACCES_STATS,  # Accès aux statistiques uniquement
        "paiements": ACCES_STATUT,  # Peut vérifier si un élève est en règle
        "reductions": ACCES_REFUS,
        "rapports": ACCES_REFUS,
        "parametrage": ACCES_REFUS,
        "journal_financier": ACCES_REFUS,
        "budgets": ACCES_REFUS
    },

    # Titulaire - accès très limité
    TITULAIRE_ROLE: {
        "categories_frais": ACCES_LECTURE,
        "configurations_frais": ACCES_LECTURE,
        "factures": ACCES_STATUT,  # Juste statut de paiement pour sa classe
        "paiements": ACCES_REFUS,
        "reductions": ACCES_REFUS,
        "rapports": ACCES_REFUS,
        "parametrage": ACCES_REFUS,
        "journal_financier": ACCES_REFUS,
        "budgets": ACCES_REFUS
    },

    # Enseignant - accès minimal
    ENSEIGNANT_ROLE: {
        "categories_frais": ACCES_LECTURE,
        "configurations_frais": ACCES_LECTURE,
        "factures": ACCES_STATUT,  # Juste statut binaire (payé/non payé)
        "paiements": ACCES_REFUS,
        "reductions": ACCES_REFUS,
        "rapports": ACCES_REFUS,
        "parametrage": ACCES_REFUS,
        "journal_financier": ACCES_REFUS,
        "budgets": ACCES_REFUS
    },

    # Admin d'école - accès en lecture principalement
    ADMIN_ROLE: {
        "categories_frais": ACCES_COMPLET,
        "configurations_frais": ACCES_COMPLET,
        "factures": ACCES_STATS,  # Statistiques uniquement
        "paiements": ACCES_STATS,  # Statistiques uniquement
        "reductions": ACCES_STATS,
        "rapports": ACCES_COMPLET,
        "parametrage": ACCES_COMPLET,
        "journal_financier": ACCES_STATS,
        "budgets": ACCES_LECTURE
    },

    # Super Admin - accès très limité aux données financières sensibles
    SUPER_ADMIN_ROLE: {
        "categories_frais": ACCES_COMPLET,
        "configurations_frais": ACCES_COMPLET,
        "factures": ACCES_STATS,  # Statistiques anonymisées uniquement
        "paiements": ACCES_STATS,  # Statistiques anonymisées uniquement
        "reductions": ACCES_STATS,
        "rapports": ACCES_STATS,
        "parametrage": ACCES_COMPLET,
        "journal_financier": ACCES_STATS,
        "budgets": ACCES_STATS
    }
}

# Accès par défaut pour les rôles non spécifiés
ACCES_PAR_DEFAUT = {
    "categories_frais": ACCES_LECTURE,
    "configurations_frais": ACCES_LECTURE,
    "factures": ACCES_REFUS,
    "paiements": ACCES_REFUS,
    "reductions": ACCES_REFUS,
    "rapports": ACCES_REFUS,
    "parametrage": ACCES_REFUS,
    "journal_financier": ACCES_REFUS,
    "budgets": ACCES_REFUS
}

async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict:
    """
    Vérifie le token JWT avec le service d'authentification
    """
    token = credentials.credentials

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                AUTH_SERVICE_URL,
                json={"token": token}
            )

            if response.status_code != 200:
                log_security_event(
                    "TOKEN_INVALID",
                    {"status_code": response.status_code},
                    "WARNING"
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token invalide ou expiré"
                )

            # Journaliser l'authentification réussie
            token_data = response.json()
            if "user" in token_data:
                logger.info(f"Authentification réussie pour l'utilisateur {token_data['user'].get('id')} avec le rôle {token_data['user'].get('role')}")

            return token_data
        except httpx.RequestError as e:
            logger.error(f"Erreur de communication avec le service d'authentification: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Service d'authentification indisponible"
            )

async def get_current_user(token_data: Dict = Depends(verify_token)) -> Dict:
    """
    Récupère l'utilisateur actuel à partir des données du token
    """
    if not token_data or "user" not in token_data:
        log_security_event(
            "USER_INFO_MISSING",
            {"token_data": "information d'utilisateur manquante"},
            "WARNING"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Impossible de vérifier les informations d'utilisateur"
        )

    return token_data["user"]

async def get_tenant_id(token_data: Dict = Depends(verify_token)) -> str:
    """
    Récupère l'ID du tenant à partir des données du token
    """
    # Vérifier d'abord dans les headers (pour les API publiques ou les tests)
    tenant_header = None  # À récupérer depuis la requête si nécessaire

    if tenant_header:
        return tenant_header

    if not token_data or "tenant_id" not in token_data:
        # Utiliser le tenant par défaut si aucun n'est spécifié
        return os.getenv("DEFAULT_TENANT_ID", "default")

    return token_data["tenant_id"]

def has_role(required_roles: List[str]):
    """
    Vérifie si l'utilisateur a l'un des rôles requis
    """
    async def role_checker(request: Request, user: Dict = Depends(get_current_user)):
        if "role" not in user:
            log_security_event(
                "ROLE_MISSING",
                {"user_id": user.get("id", "unknown")},
                "WARNING"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Rôle d'utilisateur non spécifié"
            )

        user_role = user["role"]

        if user_role not in required_roles:
            # Journaliser la tentative d'accès non autorisé
            log_security_event(
                "UNAUTHORIZED_ACCESS_ATTEMPT",
                {
                    "user_id": user.get("id", "unknown"),
                    "user_role": user_role,
                    "required_roles": required_roles,
                    "path": request.url.path,
                    "method": request.method,
                    "client_ip": request.client.host if request.client else "unknown"
                },
                "WARNING"
            )

            # Journaliser dans les logs d'audit
            audit_operation(
                "tentative_acces_non_autorise",
                "utilisateur",
                user.get("id"),
                user.get("id"),
                None  # tenant_id, à compléter si nécessaire
            )

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé. Rôle requis: {', '.join(required_roles)}"
            )

        return user

    return role_checker

def check_resource_access(resource_type: str, required_access_level: str):
    """
    Vérifie si l'utilisateur a le niveau d'accès requis pour la ressource spécifiée
    """
    async def access_checker(request: Request, user: Dict = Depends(get_current_user)):
        if "role" not in user:
            log_security_event(
                "ROLE_MISSING",
                {"user_id": user.get("id", "unknown")},
                "WARNING"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Rôle d'utilisateur non spécifié"
            )

        user_role = user["role"]

        # Déterminer le niveau d'accès de l'utilisateur pour cette ressource
        role_access = MATRICE_ACCES.get(user_role, ACCES_PAR_DEFAUT)
        user_access_level = role_access.get(resource_type, ACCES_REFUS)

        # Vérifier si le niveau d'accès est suffisant
        access_granted = False

        if required_access_level == ACCES_COMPLET:
            access_granted = (user_access_level == ACCES_COMPLET)
        elif required_access_level == ACCES_MODIFICATION:
            access_granted = (user_access_level in [ACCES_COMPLET, ACCES_MODIFICATION])
        elif required_access_level == ACCES_LECTURE:
            access_granted = (user_access_level in [ACCES_COMPLET, ACCES_MODIFICATION, ACCES_LECTURE, ACCES_STATS])
        elif required_access_level == ACCES_STATS:
            access_granted = (user_access_level in [ACCES_COMPLET, ACCES_MODIFICATION, ACCES_LECTURE, ACCES_STATS])
        elif required_access_level == ACCES_STATUT:
            access_granted = (user_access_level in [ACCES_COMPLET, ACCES_MODIFICATION, ACCES_LECTURE, ACCES_STATS, ACCES_STATUT])

        if not access_granted:
            # Journaliser la tentative d'accès non autorisé
            log_security_event(
                "UNAUTHORIZED_RESOURCE_ACCESS",
                {
                    "user_id": user.get("id", "unknown"),
                    "user_role": user_role,
                    "resource_type": resource_type,
                    "required_access": required_access_level,
                    "user_access": user_access_level,
                    "path": request.url.path,
                    "method": request.method
                },
                "WARNING"
            )

            # Journaliser dans les logs d'audit
            audit_operation(
                "tentative_acces_ressource_non_autorise",
                resource_type,
                None,  # entity_id
                user.get("id"),
                None  # tenant_id, à compléter si nécessaire
            )

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé à la ressource {resource_type}. Niveau d'accès requis: {required_access_level}"
            )

        # Si l'accès est accordé, journaliser l'accès réussi (pour les ressources sensibles)
        if resource_type in ["factures", "paiements", "journal_financier", "budgets"]:
            audit_operation(
                "acces_ressource_autorise",
                resource_type,
                None,  # entity_id
                user.get("id"),
                None  # tenant_id, à compléter si nécessaire
            )

        return user

    return access_checker

# Fonctions d'accès spécifiques pour les différentes ressources
def acces_complet_factures():
    """Vérifie si l'utilisateur a un accès complet aux factures
    
    Cette fonction applique une politique de sécurité stricte:
    - Les comptables et préfets ont un accès complet
    - Les super administrateurs sont explicitement bloqués
    - Toutes les tentatives d'accès sont enregistrées
    """
    async def verify_access(request: Request, current_user: dict = Depends(get_current_user)):
        if not current_user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Non authentifié"
            )
        
        # Vérifier les rôles autorisés pour l'accès complet aux factures
        roles_autorises = [COMPTABLE_ROLE, PREFET_ROLE]
        a_acces = any(role in current_user.get("roles", []) for role in roles_autorises)
        
        # Accès explicitement interdit pour les super administrateurs pour la sécurité
        if SUPER_ADMIN_ROLE in current_user.get("roles", []):
            a_acces = False
            
        if not a_acces:
            # Enregistrer la tentative d'accès non autorisée
            client_ip = request.client.host if request.client else "unknown"
            log_security_event(
                "UNAUTHORIZED_FINANCIAL_ACCESS",
                {
                    "user_id": current_user.get("id", "unknown"),
                    "username": current_user.get("username", "unknown"),
                    "client_ip": client_ip,
                    "resource": "factures",
                    "access_level": ACCES_COMPLET,
                    "path": request.url.path,
                    "method": request.method
                },
                "WARNING"
            )
            
            # Enregistrer dans l'audit trail pour pouvoir suivre toutes les tentatives
            audit_operation(
                "tentative_acces_non_autorise",
                "factures",
                None,  # entity_id
                current_user.get("id"),
                current_user.get("tenant_id")
            )
            
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès interdit. Vous n'avez pas les autorisations nécessaires pour gérer les factures."
            )
        
        # Enregistrer l'accès autorisé pour l'audit
        audit_operation(
            "acces_finances_autorise",
            "factures",
            None,  # entity_id
            current_user.get("id"),
            current_user.get("tenant_id")
        )
        
        return current_user
    
    return verify_access

def acces_modification_factures():
    return check_resource_access("factures", ACCES_MODIFICATION)

def acces_lecture_factures():
    return check_resource_access("factures", ACCES_LECTURE)

def acces_stats_factures():
    return check_resource_access("factures", ACCES_STATS)

def acces_statut_factures():
    return check_resource_access("factures", ACCES_STATUT)

def acces_complet_paiements():
    return check_resource_access("paiements", ACCES_COMPLET)

def acces_lecture_paiements():
    return check_resource_access("paiements", ACCES_LECTURE)

def acces_stats_paiements():
    return check_resource_access("paiements", ACCES_STATS)

def acces_categories_frais(niveau_acces: str):
    return check_resource_access("categories_frais", niveau_acces)

def acces_configurations_frais(niveau_acces: str):
    return check_resource_access("configurations_frais", niveau_acces)

def acces_reductions(niveau_acces: str):
    return check_resource_access("reductions", niveau_acces)

def acces_rapports(niveau_acces: str):
    return check_resource_access("rapports", niveau_acces)

def acces_parametrage(niveau_acces: str):
    return check_resource_access("parametrage", niveau_acces)

def acces_journal_financier(niveau_acces: str):
    return check_resource_access("journal_financier", niveau_acces)

def acces_budgets(niveau_acces: str):
    return check_resource_access("budgets", niveau_acces)


async def is_comptable(token_data: Dict = Depends(verify_token)) -> bool:
    """
    Vérifie si l'utilisateur est un comptable
    """
    user_roles = token_data.get("roles", [])
    if not user_roles:
        log_security_event(
            "ACCESS_DENIED",
            {"reason": "Aucun rôle trouvé dans le token"},
            "WARNING"
        )
        return False
    
    return COMPTABLE_ROLE in user_roles


async def is_admin(token_data: Dict = Depends(verify_token)) -> bool:
    """
    Vérifie si l'utilisateur est un administrateur (admin ou super_admin)
    """
    user_roles = token_data.get("roles", [])
    if not user_roles:
        log_security_event(
            "ACCESS_DENIED",
            {"reason": "Aucun rôle trouvé dans le token"},
            "WARNING"
        )
        return False
    
    return ADMIN_ROLE in user_roles or SUPER_ADMIN_ROLE in user_roles


async def get_system_token() -> str:
    """
    Génère un token d'authentification pour les requêtes système
    Ce token est utilisé pour les appels internes entre services
    """
    # Dans un environnement de production, nous utiliserions JWT.encode pour générer un vrai token
    # Pour les tests, nous utilisons un token fixe
    return "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzeXN0ZW0iLCJuYW1lIjoiU3lzdGVtIiwicm9sZXMiOltcInN5c3RlbVwiXSwiYWNjZXNzX3Rva2VuXCI6InN5c3RlbS10b2tlbiIsImlhdCI6MTUxNjIzOTAyMn0.KIN7xNIKqR8W9HSj0x9FzQj9KIokkpC6nX5TdiLHuAM"
