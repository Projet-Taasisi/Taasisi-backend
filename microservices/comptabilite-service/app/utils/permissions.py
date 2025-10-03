"""
Module de gestion des autorisations détaillées pour le service de comptabilité
Ce module étend les fonctionnalités de base d'authentification avec une gestion fine
des permissions selon les rôles dans un contexte scolaire
"""
import os
import logging
from typing import Dict, List, Optional, Set, Tuple, Any
from datetime import datetime
from fastapi import Depends, HTTPException, status, Request
from pydantic import BaseModel

from app.utils.security import log_security_event, audit_operation
from app.utils.auth import (
    get_current_user,
    COMPTABLE_ROLE, DIRECTEUR_ROLE, PREFET_ROLE, DIRECTEUR_ETUDES_ROLE,
    DIRECTEUR_DISCIPLINE_ROLE, SECRETAIRE_ROLE, TITULAIRE_ROLE,
    ENSEIGNANT_ROLE, ADMIN_ROLE, SUPER_ADMIN_ROLE,
    ACCES_COMPLET, ACCES_MODIFICATION, ACCES_LECTURE, ACCES_STATS,
    ACCES_STATUT, ACCES_REFUS, MATRICE_ACCES
)

# Configuration du logger
logger = logging.getLogger("comptabilite-service.permissions")

# Chargement des configurations depuis les variables d'environnement
ROLE_BASED_ACCESS_CONTROL = os.getenv("ROLE_BASED_ACCESS_CONTROL", "true").lower() == "true"
STRICT_FINANCIAL_BOUNDARIES = os.getenv("STRICT_FINANCIAL_BOUNDARIES", "true").lower() == "true"
PREFET_OVERRIDE_ENABLED = os.getenv("PREFET_OVERRIDE_ENABLED", "true").lower() == "true"
DIRECTEUR_APPROVAL_REQUIRED = os.getenv("DIRECTEUR_APPROVAL_REQUIRED", "true").lower() == "true"
ACCESS_AUDIT_LOGGING = os.getenv("ACCESS_AUDIT_LOGGING", "true").lower() == "true"
ROLE_HIERARCHY_ENFORCEMENT = os.getenv("ROLE_HIERARCHY_ENFORCEMENT", "true").lower() == "true"

# Seuil financier à partir duquel l'approbation du directeur est requise (en unité monétaire)
MONTANT_APPROBATION_DIRECTEUR = float(os.getenv("MONTANT_APPROBATION_DIRECTEUR", "1000"))

# Définition de la hiérarchie des rôles (du plus élevé au plus bas)
HIERARCHIE_ROLES = [
    PREFET_ROLE,
    DIRECTEUR_ROLE,
    COMPTABLE_ROLE,
    DIRECTEUR_ETUDES_ROLE,
    DIRECTEUR_DISCIPLINE_ROLE,
    SECRETAIRE_ROLE,
    TITULAIRE_ROLE,
    ENSEIGNANT_ROLE
]

# Modèle Pydantic pour les demandes d'approbation
class DemandeApprobation(BaseModel):
    id: Optional[int] = None
    demandeur_id: int
    approbateur_role: str  # Rôle requis pour approuver
    type_operation: str
    entite_type: str
    entite_id: Optional[int] = None
    details: Dict[str, Any]
    date_demande: datetime = datetime.utcnow()
    date_approbation: Optional[datetime] = None
    approuve: Optional[bool] = None
    raison_rejet: Optional[str] = None
    tenant_id: str
    
# Registre des opérations nécessitant une approbation
OPERATIONS_AVEC_APPROBATION = {
    "paiement_montant_eleve": {
        "description": "Paiement dépassant le seuil financier",
        "role_approbateur": DIRECTEUR_ROLE,
        "conditions": lambda details: details.get("montant", 0) > MONTANT_APPROBATION_DIRECTEUR
    },
    "reduction_frais": {
        "description": "Réduction des frais scolaires",
        "role_approbateur": PREFET_ROLE,
        "conditions": lambda details: True  # Toutes les réductions nécessitent une approbation
    },
    "annulation_paiement": {
        "description": "Annulation d'un paiement",
        "role_approbateur": DIRECTEUR_ROLE,
        "conditions": lambda details: details.get("montant", 0) > 100  # Seuil d'approbation pour annulations
    },
    "modification_configuration_frais": {
        "description": "Modification de la configuration des frais",
        "role_approbateur": PREFET_ROLE,
        "conditions": lambda details: True  # Toutes les modifications de configuration nécessitent une approbation
    }
}

def verifier_position_hierarchique(role_utilisateur: str, role_requis: str) -> bool:
    """
    Vérifie si un rôle est supérieur ou égal à un autre dans la hiérarchie
    
    Args:
        role_utilisateur: Le rôle de l'utilisateur
        role_requis: Le rôle requis pour l'opération
        
    Returns:
        True si le rôle de l'utilisateur est supérieur ou égal au rôle requis
    """
    if not ROLE_HIERARCHY_ENFORCEMENT:
        return role_utilisateur == role_requis
    
    # Si le rôle n'est pas dans la hiérarchie, on considère qu'il est au bas de l'échelle
    try:
        index_utilisateur = HIERARCHIE_ROLES.index(role_utilisateur)
    except ValueError:
        index_utilisateur = len(HIERARCHIE_ROLES)
        
    try:
        index_requis = HIERARCHIE_ROLES.index(role_requis)
    except ValueError:
        index_requis = len(HIERARCHIE_ROLES)
    
    # Plus l'index est petit, plus le rôle est élevé dans la hiérarchie
    return index_utilisateur <= index_requis

def verifier_autorisation_ressource(
    roles_utilisateur: List[str],
    ressource: str,
    niveau_acces_requis: str
) -> Tuple[bool, str]:
    """
    Vérifie si les rôles de l'utilisateur lui donnent accès à une ressource
    
    Args:
        roles_utilisateur: Liste des rôles de l'utilisateur
        ressource: Type de ressource à accéder
        niveau_acces_requis: Niveau d'accès requis (ACCES_COMPLET, ACCES_LECTURE, etc.)
        
    Returns:
        Tuple (autorisé, raison)
    """
    if not ROLE_BASED_ACCESS_CONTROL:
        return True, ""
    
    # Super admin a accès à tout sauf si STRICT_FINANCIAL_BOUNDARIES est activé
    if SUPER_ADMIN_ROLE in roles_utilisateur:
        if STRICT_FINANCIAL_BOUNDARIES and ressource in ["factures", "paiements", "journal_financier"]:
            return False, "Les super administrateurs n'ont pas accès aux données financières sensibles"
        return True, ""
    
    # Vérification des rôles individuels
    for role in roles_utilisateur:
        if role not in MATRICE_ACCES:
            continue
            
        role_permissions = MATRICE_ACCES[role]
        if ressource not in role_permissions:
            continue
            
        niveau_acces_role = role_permissions[ressource]
        
        # Vérifier si le niveau d'accès du rôle est suffisant
        if niveau_acces_role == ACCES_COMPLET:
            return True, ""
        elif niveau_acces_role == ACCES_MODIFICATION and niveau_acces_requis in [ACCES_MODIFICATION, ACCES_LECTURE, ACCES_STATS, ACCES_STATUT]:
            return True, ""
        elif niveau_acces_role == ACCES_LECTURE and niveau_acces_requis in [ACCES_LECTURE, ACCES_STATS, ACCES_STATUT]:
            return True, ""
        elif niveau_acces_role == ACCES_STATS and niveau_acces_requis in [ACCES_STATS, ACCES_STATUT]:
            return True, ""
        elif niveau_acces_role == ACCES_STATUT and niveau_acces_requis == ACCES_STATUT:
            return True, ""
    
    # Le préfet peut contourner certaines restrictions
    if PREFET_OVERRIDE_ENABLED and PREFET_ROLE in roles_utilisateur:
        return True, "Accès accordé par contournement du préfet"
        
    return False, f"Aucun des rôles de l'utilisateur n'a le niveau d'accès {niveau_acces_requis} pour {ressource}"

def autorisation_ressource(ressource: str, niveau_acces_requis: str):
    """
    Dépendance FastAPI pour vérifier l'autorisation d'accès à une ressource
    
    Args:
        ressource: Type de ressource à accéder
        niveau_acces_requis: Niveau d'accès requis
    """
    async def verification_autorisation(request: Request, current_user: dict = Depends(get_current_user)):
        if not current_user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Non authentifié"
            )
        
        roles_utilisateur = current_user.get("roles", [])
        autorise, raison = verifier_autorisation_ressource(
            roles_utilisateur, ressource, niveau_acces_requis
        )
        
        # Enregistrer l'accès pour audit si configuré
        if ACCESS_AUDIT_LOGGING:
            log_data = {
                "user_id": current_user.get("id"),
                "username": current_user.get("username", "unknown"),
                "roles": roles_utilisateur,
                "resource": ressource,
                "access_level_required": niveau_acces_requis,
                "authorized": autorise,
                "reason": raison,
                "path": request.url.path,
                "method": request.method,
                "client_ip": request.client.host if request.client else "unknown"
            }
            
            if autorise:
                log_security_event("RESOURCE_ACCESS_GRANTED", log_data, "INFO")
            else:
                log_security_event("RESOURCE_ACCESS_DENIED", log_data, "WARNING")
                
            # Enregistrer dans l'audit trail
            audit_operation(
                "acces_ressource" if autorise else "acces_refuse_ressource",
                ressource,
                None,  # entity_id
                current_user.get("id"),
                current_user.get("tenant_id")
            )
        
        if not autorise:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé: {raison}"
            )
            
        return current_user
    
    return verification_autorisation

def verification_approbation_requise(
    type_operation: str,
    details: Dict[str, Any]
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Vérifie si une opération nécessite une approbation
    
    Args:
        type_operation: Type d'opération à effectuer
        details: Détails de l'opération
        
    Returns:
        Tuple (approbation_requise, role_approbateur, description)
    """
    if type_operation not in OPERATIONS_AVEC_APPROBATION:
        return False, None, None
        
    config_operation = OPERATIONS_AVEC_APPROBATION[type_operation]
    
    # Vérifier si les conditions pour nécessiter une approbation sont remplies
    if config_operation["conditions"](details):
        return True, config_operation["role_approbateur"], config_operation["description"]
        
    return False, None, None

def creer_demande_approbation(
    demandeur_id: int,
    approbateur_role: str,
    type_operation: str,
    entite_type: str,
    entite_id: Optional[int],
    details: Dict[str, Any],
    tenant_id: str
) -> DemandeApprobation:
    """
    Crée une demande d'approbation
    
    Args:
        demandeur_id: ID de l'utilisateur qui fait la demande
        approbateur_role: Rôle requis pour approuver
        type_operation: Type d'opération à effectuer
        entite_type: Type d'entité concernée
        entite_id: ID de l'entité concernée (optionnel)
        details: Détails de l'opération
        tenant_id: ID du tenant
        
    Returns:
        La demande d'approbation créée
    """
    # Dans une implémentation réelle, cette fonction sauvegarderait la demande en base de données
    # Pour cette simulation, nous retournons simplement un objet
    demande = DemandeApprobation(
        demandeur_id=demandeur_id,
        approbateur_role=approbateur_role,
        type_operation=type_operation,
        entite_type=entite_type,
        entite_id=entite_id,
        details=details,
        tenant_id=tenant_id
    )
    
    # Enregistrer l'événement
    log_security_event(
        "APPROVAL_REQUEST_CREATED",
        {
            "demandeur_id": demandeur_id,
            "approbateur_role": approbateur_role,
            "type_operation": type_operation,
            "entite_type": entite_type,
            "entite_id": entite_id,
            "details": details
        },
        "INFO"
    )
    
    return demande

def peut_approuver_demande(
    roles_utilisateur: List[str],
    demande: DemandeApprobation
) -> bool:
    """
    Vérifie si un utilisateur peut approuver une demande
    
    Args:
        roles_utilisateur: Liste des rôles de l'utilisateur
        demande: La demande d'approbation
        
    Returns:
        True si l'utilisateur peut approuver la demande
    """
    # Vérifier si l'utilisateur a le rôle requis
    role_requis = demande.approbateur_role
    
    for role in roles_utilisateur:
        if role == role_requis or (ROLE_HIERARCHY_ENFORCEMENT and verifier_position_hierarchique(role, role_requis)):
            return True
            
    return False

def autorisation_operationnel(
    ressource: str,
    niveau_acces_requis: str,
    verification_approbation: bool = True
):
    """
    Dépendance FastAPI complète pour vérifier l'autorisation d'accès à une ressource
    avec prise en charge des approbations si nécessaire
    
    Args:
        ressource: Type de ressource à accéder
        niveau_acces_requis: Niveau d'accès requis
        verification_approbation: Si True, vérifie si une approbation est requise
    """
    async def verification_autorisation_operationnel(
        request: Request,
        current_user: dict = Depends(get_current_user)
    ):
        # D'abord vérifier l'autorisation de base
        await autorisation_ressource(ressource, niveau_acces_requis)(request, current_user)
        
        # Si la vérification d'approbation n'est pas requise, retourner l'utilisateur
        if not verification_approbation:
            return current_user
            
        # Dans une implémentation réelle, on récupérerait les données de la requête
        # pour vérifier si une approbation est requise
        # Pour cette simulation, on suppose que la requête contient un champ operation_type
        # et des détails dans le corps de la requête
        
        # Exemple: vérifier si une approbation est requise pour un paiement de montant élevé
        if request.method == "POST" and "paiements" in request.url.path:
            # Dans une vraie implémentation, on récupérerait les détails du corps de la requête
            # Pour cette simulation, on suppose un montant fictif pour démontrer le concept
            details_fictifs = {"montant": 1500}  # Montant fictif pour l'exemple
            
            approbation_requise, role_approbateur, description = verification_approbation_requise(
                "paiement_montant_eleve", details_fictifs
            )
            
            if approbation_requise:
                # Vérifier si l'utilisateur peut auto-approuver (a le rôle d'approbateur)
                roles_utilisateur = current_user.get("roles", [])
                auto_approbation = any(
                    role == role_approbateur or 
                    (ROLE_HIERARCHY_ENFORCEMENT and verifier_position_hierarchique(role, role_approbateur))
                    for role in roles_utilisateur
                )
                
                if not auto_approbation:
                    # Créer une demande d'approbation
                    demande = creer_demande_approbation(
                        current_user.get("id"),
                        role_approbateur,
                        "paiement_montant_eleve",
                        "paiement",
                        None,  # entity_id non disponible avant création
                        details_fictifs,
                        current_user.get("tenant_id")
                    )
                    
                    # Dans une vraie implémentation, on pourrait retourner un statut spécial
                    # indiquant que l'opération est en attente d'approbation
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Opération en attente d'approbation par un {role_approbateur}"
                    )
        
        return current_user
    
    return verification_autorisation_operationnel

# Fonctions d'autorisation spécifiques pour les factures
def autorisation_factures(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("factures", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour les paiements
def autorisation_paiements(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("paiements", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour les réductions
def autorisation_reductions(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("reductions", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour les rapports
def autorisation_rapports(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("rapports", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour les catégories de frais
def autorisation_categories_frais(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("categories_frais", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour les configurations de frais
def autorisation_configurations_frais(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("configurations_frais", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour le journal financier
def autorisation_journal_financier(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("journal_financier", niveau_acces_requis)

# Fonctions d'autorisation spécifiques pour les budgets
def autorisation_budgets(niveau_acces_requis: str = ACCES_COMPLET):
    return autorisation_operationnel("budgets", niveau_acces_requis)
