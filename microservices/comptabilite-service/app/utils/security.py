"""
Utilitaires de sécurité pour le service de comptabilité
"""
import os
import secrets
import logging
import time
import json
from fastapi import HTTPException, Request, status
from typing import Dict, List, Callable, Optional, Any, Tuple
import hashlib
import re
from datetime import datetime, timedelta

# Configuration du logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("comptabilite-service.security")

# Limite de requêtes par défaut
DEFAULT_RATE_LIMIT = 100  # Requêtes par minute
DEFAULT_RATE_LIMIT_WINDOW = 60  # Secondes

# Cache pour le rate limiting (en production, utiliser Redis)
rate_limit_cache: Dict[str, Dict[str, Any]] = {}

class SecurityViolationError(Exception):
    """Exception levée lors d'une violation de sécurité"""
    pass

def sanitize_input(input_string: str) -> str:
    """
    Sanitize les entrées pour éviter les injections SQL et autres attaques
    """
    if not input_string:
        return input_string
    
    # Supprimer les caractères dangereux
    sanitized = re.sub(r'[;\'"\\]', '', input_string)
    
    return sanitized

def validate_tenant_id(tenant_id: str) -> bool:
    """
    Valide que le tenant_id ne contient que des caractères alphanumériques et tirets
    """
    if not tenant_id:
        return False
    
    return bool(re.match(r'^[a-zA-Z0-9\-_]+$', tenant_id))

def generate_secure_token(length: int = 32) -> str:
    """
    Génère un token sécurisé aléatoire
    """
    return secrets.token_hex(length)

def hash_password(password: str, salt: Optional[str] = None) -> tuple:
    """
    Hash un mot de passe avec un sel aléatoire
    Retourne le hash et le sel utilisé
    """
    if not salt:
        salt = secrets.token_hex(16)
    
    # Hash avec SHA-256 (en production, utiliser bcrypt ou Argon2)
    pwdhash = hashlib.pbkdf2_hmac(
        'sha256', 
        password.encode('utf-8'), 
        salt.encode('utf-8'), 
        100000
    ).hex()
    
    return pwdhash, salt

def verify_password(stored_hash: str, stored_salt: str, provided_password: str) -> bool:
    """
    Vérifie si un mot de passe correspond au hash stocké
    """
    calculated_hash, _ = hash_password(provided_password, stored_salt)
    return secrets.compare_digest(calculated_hash, stored_hash)

def log_security_event(event_type: str, details: Dict[str, Any], severity: str = "INFO") -> None:
    """
    Enregistre un événement de sécurité dans les logs
    """
    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "event_type": event_type,
        "severity": severity,
        "details": details
    }
    
    if severity == "CRITICAL":
        logger.critical(f"SECURITY EVENT: {log_entry}")
    elif severity == "WARNING":
        logger.warning(f"SECURITY EVENT: {log_entry}")
    else:
        logger.info(f"SECURITY EVENT: {log_entry}")

def rate_limit(request: Request, limit: int = DEFAULT_RATE_LIMIT, window: int = DEFAULT_RATE_LIMIT_WINDOW) -> None:
    """
    Applique un rate limiting sur les requêtes
    """
    # Identifier l'appelant (IP ou utilisateur si authentifié)
    client_ip = request.client.host if request.client else "unknown"
    
    # Créer une clé unique pour cet appelant
    key = f"rate_limit:{client_ip}"
    
    current_time = time.time()
    
    # Récupérer ou créer les données de rate limiting pour cet appelant
    if key not in rate_limit_cache:
        rate_limit_cache[key] = {
            "count": 0,
            "reset_at": current_time + window
        }
    
    # Réinitialiser le compteur si la fenêtre est passée
    if current_time > rate_limit_cache[key]["reset_at"]:
        rate_limit_cache[key] = {
            "count": 0,
            "reset_at": current_time + window
        }
    
    # Incrémenter le compteur
    rate_limit_cache[key]["count"] += 1
    
    # Vérifier si la limite est dépassée
    if rate_limit_cache[key]["count"] > limit:
        log_security_event(
            "RATE_LIMIT_EXCEEDED",
            {"client_ip": client_ip, "count": rate_limit_cache[key]["count"], "limit": limit},
            "WARNING"
        )
        
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again later."
        )

def audit_operation(operation: str, entity_type: str, entity_id: Optional[int] = None, user_id: Optional[int] = None, tenant_id: Optional[str] = None) -> None:
    """
    Enregistre une opération dans les logs d'audit
    """
    audit_data = {
        "timestamp": datetime.utcnow().isoformat(),
        "operation": operation,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "user_id": user_id,
        "tenant_id": tenant_id
    }
    
    logger.info(f"AUDIT: {audit_data}")

def detect_suspicious_activity(request: Request, user_id: Optional[int] = None, tenant_id: Optional[str] = None) -> bool:
    """
    Détecte des activités suspectes dans les requêtes
    """
    # Vérifier les en-têtes HTTP pour des tentatives de manipulation
    headers = request.headers
    user_agent = headers.get("user-agent", "")
    
    # Liste des agents utilisateurs suspects (à enrichir)
    suspicious_agents = ["sqlmap", "dirbuster", "nikto", "nmap", "hydra"]
    
    if any(agent in user_agent.lower() for agent in suspicious_agents):
        log_security_event(
            "SUSPICIOUS_USER_AGENT",
            {"user_agent": user_agent, "client_ip": request.client.host if request.client else "unknown"},
            "WARNING"
        )
        return True
    
    # Vérifier les paramètres de requête pour des injections SQL ou XSS
    params = dict(request.query_params)
    body = None
    try:
        body = request.json()
    except:
        pass
    
    # Motifs suspects dans les paramètres ou le corps
    suspicious_patterns = ["'--", "OR 1=1", "<script>", "javascript:", "onload=", "UNION SELECT"]
    
    all_inputs = []
    all_inputs.extend([str(v) for v in params.values()])
    
    if body and isinstance(body, dict):
        all_inputs.extend([str(v) for v in body.values() if isinstance(v, (str, int, float))])
    
    for input_value in all_inputs:
        if any(pattern in input_value for pattern in suspicious_patterns):
            log_security_event(
                "SUSPICIOUS_INPUT",
                {"input": input_value, "client_ip": request.client.host if request.client else "unknown", "user_id": user_id},
                "WARNING"
            )
            return True
    
    return False

def validate_sensitive_operation(
    request: Request, 
    operation: str, 
    entity_type: str,
    entity_id: Optional[int] = None,
    user_id: Optional[int] = None,
    tenant_id: Optional[str] = None
) -> None:
    """
    Valide une opération sensible avant de l'exécuter
    """
    # Vérifier les activités suspectes
    if detect_suspicious_activity(request, user_id, tenant_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation rejected due to suspicious activity"
        )
    
    # Enregistrer l'opération dans les logs d'audit
    audit_operation(operation, entity_type, entity_id, user_id, tenant_id)


def detect_financial_fraud(
    operation_type: str,
    amount: float, 
    user_id: str,
    entity_type: str,
    entity_id: Optional[int] = None,
    previous_operations: Optional[List[Dict[str, Any]]] = None,
    tenant_id: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Détecte des comportements frauduleux potentiels dans les opérations financières
    
    Paramètres:
    - operation_type: Type d'opération (création de facture, paiement, etc.)
    - amount: Montant impliqué dans l'opération
    - user_id: Identifiant de l'utilisateur effectuant l'opération
    - entity_type: Type d'entité concernée (facture, paiement, etc.)
    - entity_id: Identifiant de l'entité, si applicable
    - previous_operations: Liste des opérations antérieures pour analyse
    - tenant_id: Identifiant du tenant
    
    Retourne:
    - Un tuple (fraude_détectée, raison)
    """
    # Charger la configuration de détection de fraude
    fraud_detection_enabled = os.getenv("FRAUD_DETECTION_ENABLED", "true").lower() == "true"
    
    if not fraud_detection_enabled:
        return False, ""
    
    # Initialiser les drapeaux de détection
    is_suspicious = False
    reason = ""
    
    # 1. Vérifier les montants anormalement élevés
    # Ces seuils devraient être configurés selon le contexte de l'école
    abnormal_amount_threshold = 10000.0  # Exemple: 10,000 unités monétaires
    
    if amount > abnormal_amount_threshold:
        is_suspicious = True
        reason = f"Montant anormalement élevé: {amount}"
        
    # 2. Vérifier la fréquence des opérations
    if previous_operations:
        # Compter le nombre d'opérations récentes (dans les 24 dernières heures)
        current_time = datetime.now()
        time_threshold = current_time - timedelta(hours=24)
        
        recent_ops_count = sum(
            1 for op in previous_operations 
            if datetime.fromisoformat(op.get("timestamp", "")) > time_threshold
        )
        
        # Seuil de fréquence (configurable)
        frequency_threshold = 20  # Exemple: 20 opérations par jour
        
        if recent_ops_count > frequency_threshold:
            is_suspicious = True
            reason = f"Fréquence d'opérations anormale: {recent_ops_count} en 24h"
    
    # 3. Détecter les modèles de comportement suspects
    # Par exemple, de multiples ajustements sur le même montant
    if previous_operations and len(previous_operations) >= 3:
        # Vérifier les ajustements répétitifs sur la même entité
        if entity_id is not None:
            same_entity_ops = [op for op in previous_operations if op.get("entity_id") == entity_id]
            if len(same_entity_ops) >= 3:  # 3 opérations ou plus sur la même entité en peu de temps
                is_suspicious = True
                reason = f"Modifications répétitives sur la même entité: {entity_id}"
    
    # 4. Détecter les opérations hors des heures normales
    # Dans un contexte scolaire, les opérations financières devraient généralement se produire pendant les heures de bureau
    current_hour = current_time.hour
    if current_hour < 7 or current_hour > 18:  # Avant 7h ou après 18h
        is_suspicious = True
        reason = f"Opération financière effectuée en dehors des heures normales: {current_hour}h"
    
    # 5. Détection basée sur le rôle de l'utilisateur (pourrait être amélioré avec des données réelles)
    # Cette partie nécessiterait une base de données des rôles utilisateurs
    
    # Si une activité suspecte est détectée, l'enregistrer
    if is_suspicious:
        log_security_event(
            "POTENTIAL_FINANCIAL_FRAUD",
            {
                "operation_type": operation_type,
                "amount": amount,
                "user_id": user_id,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "reason": reason,
                "tenant_id": tenant_id
            },
            "CRITICAL"
        )
    
    return is_suspicious, reason
