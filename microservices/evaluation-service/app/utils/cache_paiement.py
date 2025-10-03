"""Module pour la gestion du cache des vérifications de paiement"""

import logging
import time
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

# Configuration du logger
logger = logging.getLogger("evaluation-service.cache_paiement")

# Cache pour les statuts de paiement
# Structure du cache: { eleve_id: { "data": {...}, "timestamp": time.time() } }
STATUT_PAIEMENT_CACHE = {}

# Durée de validité du cache en secondes (5 minutes par défaut)
CACHE_TTL = 300  # 5 minutes

def get_cached_statut_paiement(eleve_id: int) -> Optional[Dict[str, Any]]:
    """
    Récupère le statut de paiement mis en cache pour un élève
    
    Args:
        eleve_id: ID de l'élève
        
    Returns:
        Dict contenant les données mises en cache ou None si pas de cache valide
    """
    if eleve_id in STATUT_PAIEMENT_CACHE:
        cache_entry = STATUT_PAIEMENT_CACHE[eleve_id]
        timestamp = cache_entry.get("timestamp", 0)
        
        # Vérifier si le cache est encore valide
        if time.time() - timestamp < CACHE_TTL:
            return cache_entry.get("data")
        else:
            # Cache expiré, on le supprime
            del STATUT_PAIEMENT_CACHE[eleve_id]
            logger.debug(f"Cache expiré pour l'élève {eleve_id}")
    
    return None

def set_cached_statut_paiement(eleve_id: int, data: Dict[str, Any]) -> None:
    """
    Met en cache le statut de paiement d'un élève
    
    Args:
        eleve_id: ID de l'élève
        data: Données à mettre en cache
    """
    STATUT_PAIEMENT_CACHE[eleve_id] = {
        "data": data,
        "timestamp": time.time()
    }
    logger.debug(f"Mise en cache du statut de paiement pour l'élève {eleve_id}")

def clear_cached_statut_paiement(eleve_id: int) -> None:
    """
    Supprime le statut de paiement mis en cache pour un élève
    
    Args:
        eleve_id: ID de l'élève
    """
    if eleve_id in STATUT_PAIEMENT_CACHE:
        del STATUT_PAIEMENT_CACHE[eleve_id]
        logger.debug(f"Cache supprimé pour l'élève {eleve_id}")

def clear_all_cache() -> None:
    """
    Supprime tous les statuts de paiement mis en cache
    """
    global STATUT_PAIEMENT_CACHE
    STATUT_PAIEMENT_CACHE = {}
    logger.debug("Cache de paiement entièrement vidé")

def get_cache_stats() -> Dict[str, Any]:
    """
    Récupère des statistiques sur le cache
    
    Returns:
        Dict contenant des statistiques sur le cache
    """
    total_entries = len(STATUT_PAIEMENT_CACHE)
    valid_entries = 0
    expired_entries = 0
    now = time.time()
    
    for entry in STATUT_PAIEMENT_CACHE.values():
        if now - entry.get("timestamp", 0) < CACHE_TTL:
            valid_entries += 1
        else:
            expired_entries += 1
    
    return {
        "total_entries": total_entries,
        "valid_entries": valid_entries,
        "expired_entries": expired_entries,
        "cache_ttl_seconds": CACHE_TTL
    }
