"""Utilitaire pour vérifier le statut de paiement des frais scolaires"""

import os
import httpx
import logging
from typing import Dict, Any, Optional

# Import du module de cache
from .cache_paiement import (
    get_cached_statut_paiement,
    set_cached_statut_paiement,
    clear_cached_statut_paiement
)

# Configuration du logger
logger = logging.getLogger("evaluation-service.paiement")

# URL du service de comptabilité
COMPTABILITE_SERVICE_URL = os.getenv(
    "COMPTABILITE_SERVICE_URL",
    "http://localhost:8006/api"
)

# Configuration du cache
USE_CACHE = os.getenv("USE_PAYMENT_CACHE", "True").lower() in ("true", "1", "yes")


async def verifier_eleve_en_regle(eleve_id: int, token: str) -> Dict[str, Any]:
    """
    Vérifie auprès du service de comptabilité si un élève est en règle avec ses
    frais scolaires
    
    Args:
        eleve_id: ID de l'élève
        token: Token d'authentification JWT
        
    Returns:
        Dict contenant:
            - est_en_regle: bool indiquant si l'élève est en règle
            - erreur: bool indiquant si une erreur s'est produite
            - erreur_type: str indiquant le type d'erreur
            - message: str contenant un message informatif
            - factures: liste des factures impayées (le cas échéant)
    """
    logger.info(f"Vérification du statut de paiement pour l'élève {eleve_id}")
    
    # Vérifier si les données sont en cache
    if USE_CACHE:
        cached_data = get_cached_statut_paiement(eleve_id)
        if cached_data is not None:
            logger.info(f"Utilisation des données en cache pour l'élève {eleve_id}")
            return cached_data
    
    # Construction de l'URL de vérification
    url = f"{COMPTABILITE_SERVICE_URL}/verification-paiement/eleve/{eleve_id}"
    
    # Préparation des en-têtes avec le token d'authentification
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        async with httpx.AsyncClient() as client:
            logger.debug(f"Envoi de la requête au service de comptabilité: {url}")
            response = await client.get(url, headers=headers, timeout=10.0)
        
        if response.status_code == 200:
            data = response.json()
            status_msg = 'en règle' if data.get('est_en_regle', False) else 'pas en règle'
            logger.info(f"Réponse reçue: élève {eleve_id} {status_msg}")
            
            # Mettre les données en cache si activé
            if USE_CACHE:
                set_cached_statut_paiement(eleve_id, data)
                
            return data
        
        elif response.status_code in (401, 403):
            logger.error(f"Erreur d'authentification: {response.status_code}")
            result = {
                "est_en_regle": False,
                "erreur": True,
                "erreur_type": "authentification",
                "message": "Erreur d'authentification lors de la vérification.",
                "factures": []
            }
            
            # Dans le cas d'erreurs, cacher également pour éviter des requêtes répétées
            if USE_CACHE:
                set_cached_statut_paiement(eleve_id, result)
                
            return result
        
        elif response.status_code == 404:
            logger.error(f"Élève {eleve_id} non trouvé dans le service de comptabilité")
            result = {
                "est_en_regle": False,
                "erreur": True,
                "erreur_type": "donnees",
                "message": "Élève non trouvé dans le service de comptabilité.",
                "factures": []
            }
            
            if USE_CACHE:
                set_cached_statut_paiement(eleve_id, result)
                
            return result
        
        else:
            logger.error(f"Erreur lors de la vérification: code {response.status_code}")
            result = {
                "est_en_regle": False,
                "erreur": True,
                "erreur_type": "service",
                "message": f"Erreur du service: code {response.status_code}.",
                "factures": []
            }
            
            # Cache temporairement les erreurs de service pour éviter une surcharge
            if USE_CACHE:
                set_cached_statut_paiement(eleve_id, result)
                
            return result
            
    except httpx.TimeoutException:
        logger.error("Timeout lors de la connexion au service de comptabilité")
        result = {
            "est_en_regle": False,
            "erreur": True,
            "erreur_type": "timeout",
            "message": "Service de comptabilité non disponible (timeout).",
            "factures": []
        }
        
        if USE_CACHE:
            set_cached_statut_paiement(eleve_id, result)
            
        return result
        
    except httpx.RequestError as e:
        logger.error(f"Erreur de connexion au service de comptabilité: {str(e)}")
        result = {
            "est_en_regle": False,
            "erreur": True,
            "erreur_type": "connexion",
            "message": "Impossible de se connecter au service de comptabilité.",
            "factures": []
        }
        
        if USE_CACHE:
            set_cached_statut_paiement(eleve_id, result)
            
        return result
        
    except Exception as e:
        logger.error(f"Erreur inattendue: {str(e)}")
        result = {
            "est_en_regle": False,
            "erreur": True,
            "erreur_type": "interne",
            "message": "Erreur inattendue lors de la vérification.",
            "factures": []
        }
        
        # Ne pas mettre en cache les erreurs internes inattendues
        return result


async def get_factures_non_payees(eleve_id: int, token: str) -> Optional[Dict[str, Any]]:
    """
    Récupère les factures non payées d'un élève
    
    Args:
        eleve_id: ID de l'élève
        token: Token JWT pour l'authentification
        
    Returns:
        Dict contenant les détails des factures non payées ou None en cas d'erreur
    """
    # Vérifier d'abord le cache si activé
    if USE_CACHE:
        cached_data = get_cached_statut_paiement(eleve_id)
        if cached_data is not None and not cached_data.get("est_en_regle", True):
            logger.info(f"Utilisation des données de factures en cache pour l'élève {eleve_id}")
            return cached_data
    
    # Si pas de cache, faire une requête
    try:
        async with httpx.AsyncClient() as client:
            url = f"{COMPTABILITE_SERVICE_URL}/verification-paiement/eleve/{eleve_id}"
            response = await client.get(
                url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=10.0
            )
            
            if response.status_code == 200:
                data = response.json()
                if not data.get("est_en_regle", True):
                    # Mettre en cache si activé
                    if USE_CACHE:
                        set_cached_statut_paiement(eleve_id, data)
                    return data
            return None
    except Exception as e:
        logger.error(f"Exception lors de la récupération des factures: {str(e)}")
        return None
