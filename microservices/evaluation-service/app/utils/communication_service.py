"""
Utilitaire pour envoyer des notifications vers communication-service.
Remplace les anciens appels publish_message par des requêtes HTTP.
"""
import httpx
import logging
from typing import Dict, Any, Optional
import os

logger = logging.getLogger(__name__)

# URL du communication-service (à configurer via variable d'environnement)
COMMUNICATION_SERVICE_URL = os.getenv(
    "COMMUNICATION_SERVICE_URL", 
    "http://localhost:8006"
)

async def send_notification_to_communication_service(
    notification_type: str,
    data: Dict[str, Any],
    tenant_id: str,
    auth_token: Optional[str] = None
) -> bool:
    """
    Envoie une notification vers communication-service.
    
    Args:
        notification_type: Type de notification (ex: "bulletin.publie")
        data: Données de la notification
        tenant_id: ID du tenant
        auth_token: Token d'authentification (optionnel)
    
    Returns:
        bool: True si la notification a été envoyée avec succès
    """
    try:
        # Préparer les headers
        headers = {
            "Content-Type": "application/json",
            "X-Tenant-ID": tenant_id
        }
        
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        
        # Mapper les types de notification vers les types consolidés
        type_mapping = {
            "bulletin.publie": "BULLETIN_DISPONIBLE",
            "note.saisie": "NOTE_SAISIE",
            "evaluation.programmee": "EVALUATION_PROGRAMMEE",
            "validation.requise": "VALIDATION_REQUISE",
            "performance.baisse": "BAISSE_PERFORMANCE"
        }
        
        # Préparer le payload pour communication-service
        payload = {
            "type_notification": type_mapping.get(notification_type, "GENERAL"),
            "titre": _generate_title(notification_type, data),
            "message": _generate_message(notification_type, data),
            "destinataire_type": "PARENT",  # Par défaut, ajuster selon le contexte
            "destinataire_id": data.get("eleve_id"),
            "priorite": "NORMALE",
            "canal_prefere": "EMAIL",
            "donnees_contexte": data,
            "tenant_id": tenant_id
        }
        
        # Envoyer la requête vers communication-service
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{COMMUNICATION_SERVICE_URL}/api/notifications-consolidees/",
                json=payload,
                headers=headers,
                timeout=10.0
            )
            
            if response.status_code == 201:
                logger.info(f"Notification {notification_type} envoyée avec succès pour tenant {tenant_id}")
                return True
            else:
                logger.error(f"Erreur lors de l'envoi de notification {notification_type}: {response.status_code} - {response.text}")
                return False
                
    except Exception as e:
        logger.error(f"Exception lors de l'envoi de notification {notification_type}: {str(e)}")
        return False

def _generate_title(notification_type: str, data: Dict[str, Any]) -> str:
    """Génère un titre pour la notification."""
    titles = {
        "bulletin.publie": f"Bulletin disponible - Période {data.get('periode_id', 'N/A')}",
        "note.saisie": f"Nouvelle note saisie - {data.get('matiere', 'Matière')}",
        "evaluation.programmee": f"Évaluation programmée - {data.get('matiere', 'Matière')}",
        "validation.requise": "Validation requise pour bulletin",
        "performance.baisse": "Alerte - Baisse de performance détectée"
    }
    return titles.get(notification_type, "Notification académique")

def _generate_message(notification_type: str, data: Dict[str, Any]) -> str:
    """Génère un message pour la notification."""
    messages = {
        "bulletin.publie": f"Le bulletin de votre enfant est maintenant disponible. Moyenne générale: {data.get('moyenne_generale', 'N/A')}/20, Rang: {data.get('rang', 'N/A')}",
        "note.saisie": f"Une nouvelle note a été saisie pour votre enfant en {data.get('matiere', 'matière')}.",
        "evaluation.programmee": f"Une évaluation est programmée en {data.get('matiere', 'matière')} pour le {data.get('date_evaluation', 'date à confirmer')}.",
        "validation.requise": "Le bulletin de votre enfant nécessite une validation avant publication.",
        "performance.baisse": f"Une baisse de performance a été détectée. Moyenne actuelle: {data.get('moyenne_actuelle', 'N/A')}/20"
    }
    return messages.get(notification_type, "Notification concernant la scolarité de votre enfant.")

# Fonction de compatibilité pour remplacer publish_message
async def publish_message(
    message_type: str,
    data: Dict[str, Any],
    tenant_id: str,
    auth_token: Optional[str] = None
) -> bool:
    """
    Fonction de compatibilité pour remplacer les anciens appels publish_message.
    Redirige vers send_notification_to_communication_service.
    """
    return await send_notification_to_communication_service(
        message_type, data, tenant_id, auth_token
    )
