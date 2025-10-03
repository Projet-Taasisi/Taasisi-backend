"""
Client pour le service de notification
Permet d'envoyer des notifications aux approbateurs et aux demandeurs
"""
import os
import json
import httpx
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field

# Configuration du logger
logger = logging.getLogger("comptabilite-service.notifications")

# Configuration du service de communication
COMMUNICATION_SERVICE_URL = os.getenv("COMMUNICATION_SERVICE_URL", "http://communication-service:8004")
NOTIFICATION_ENDPOINT = "/api/notifications"

class TypeNotification(str, Enum):
    """Types de notifications supportés"""
    APPROBATION_REQUISE = "approbation_requise"
    APPROBATION_APPROUVEE = "approbation_approuvee"
    APPROBATION_REJETEE = "approbation_rejetee"
    APPROBATION_RAPPEL = "approbation_rappel"
    FINANCE_ALERTE = "finance_alerte"

class PrioriteCommunication(str, Enum):
    """Priorités des communications"""
    BASSE = "basse"
    NORMALE = "normale"
    HAUTE = "haute"
    URGENTE = "urgente"

class TypeDestinataire(str, Enum):
    """Types de destinataires"""
    UTILISATEUR = "utilisateur"
    ROLE = "role"
    GROUPE = "groupe"
    DEPARTEMENT = "departement"

class TypeExpediteur(str, Enum):
    """Types d'expéditeurs"""
    UTILISATEUR = "utilisateur"
    SYSTEME = "systeme"
    SERVICE = "service"

class NotificationData(BaseModel):
    """Modèle pour les données spécifiques de notification"""
    demande_id: Optional[int] = None
    type_operation: Optional[str] = None
    entite_type: Optional[str] = None
    entite_id: Optional[int] = None
    montant: Optional[float] = None
    titre_entite: Optional[str] = None
    details_supplementaires: Optional[Dict[str, Any]] = None

class NotificationAction(BaseModel):
    """Modèle pour les actions associées à une notification"""
    label: str
    url: str
    method: str = "GET"
    data: Optional[Dict[str, Any]] = None

class NotificationDestinataire(BaseModel):
    """Modèle pour un destinataire de notification"""
    id: int
    type: TypeDestinataire

class CommunicationCreate(BaseModel):
    """Modèle pour la création d'une communication"""
    titre: str
    contenu: str
    expediteur_id: int
    expediteur_type: TypeExpediteur
    priorite: PrioriteCommunication = PrioriteCommunication.NORMALE
    destinataires: List[NotificationDestinataire]
    pieces_jointes_ids: List[int] = []

class NotificationCreate(BaseModel):
    """Modèle pour la création d'une notification"""
    communication: CommunicationCreate
    type_notification: TypeNotification
    source_id: Optional[int] = None
    source_type: Optional[str] = None
    data: Dict[str, Any]
    actions: List[NotificationAction] = []
    est_automatique: bool = True
    tenant_id: str

class NotificationBatchCreate(BaseModel):
    """Modèle pour la création en lot de notifications"""
    titre: str
    contenu: str
    expediteur_id: int
    expediteur_type: TypeExpediteur = TypeExpediteur.SERVICE
    priorite: PrioriteCommunication = PrioriteCommunication.NORMALE
    type_notification: TypeNotification
    data: Dict[str, Any]
    actions: List[NotificationAction] = []
    destinataires: List[Dict[str, Any]]
    tenant_id: str

async def envoyer_notification(
    notification: NotificationCreate, 
    auth_token: str
) -> Optional[Dict[str, Any]]:
    """
    Envoie une notification au service de communication
    
    Args:
        notification: Détails de la notification à envoyer
        auth_token: Token d'authentification JWT
    
    Returns:
        Réponse du service de communication ou None en cas d'erreur
    """
    try:
        headers = {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json",
            "X-Tenant-ID": notification.tenant_id
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{COMMUNICATION_SERVICE_URL}{NOTIFICATION_ENDPOINT}",
                json=notification.dict(),
                headers=headers,
                timeout=10.0
            )
            
            if response.status_code >= 400:
                logger.error(f"Erreur lors de l'envoi de la notification: {response.status_code} - {response.text}")
                return None
            
            return response.json()
    except Exception as e:
        logger.error(f"Exception lors de l'envoi de la notification: {str(e)}")
        return None

async def envoyer_notifications_batch(
    notification_batch: NotificationBatchCreate, 
    auth_token: str
) -> Optional[Dict[str, Any]]:
    """
    Envoie un lot de notifications au service de communication
    
    Args:
        notification_batch: Lot de notifications à envoyer
        auth_token: Token d'authentification JWT
    
    Returns:
        Réponse du service de communication ou None en cas d'erreur
    """
    try:
        headers = {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json",
            "X-Tenant-ID": notification_batch.tenant_id
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{COMMUNICATION_SERVICE_URL}{NOTIFICATION_ENDPOINT}/batch",
                json=notification_batch.dict(),
                headers=headers,
                timeout=10.0
            )
            
            if response.status_code >= 400:
                logger.error(f"Erreur lors de l'envoi du lot de notifications: {response.status_code} - {response.text}")
                return None
            
            return response.json()
    except Exception as e:
        logger.error(f"Exception lors de l'envoi du lot de notifications: {str(e)}")
        return None

def creer_notification_approbation_requise(
    demande_id: int,
    demandeur_id: int,
    approbateur_role: str,
    type_operation: str,
    entite_type: str,
    entite_id: Optional[int],
    titre_entite: Optional[str],
    details: Dict[str, Any],
    tenant_id: str
) -> NotificationCreate:
    """
    Crée une notification pour une demande d'approbation requise
    
    Args:
        demande_id: ID de la demande d'approbation
        demandeur_id: ID de l'utilisateur qui a fait la demande
        approbateur_role: Rôle requis pour approuver
        type_operation: Type d'opération à approuver
        entite_type: Type d'entité concernée
        entite_id: ID de l'entité concernée (optionnel)
        titre_entite: Titre ou nom de l'entité concernée (optionnel)
        details: Détails de l'opération
        tenant_id: ID du tenant
    
    Returns:
        Objet NotificationCreate prêt à être envoyé
    """
    # Déterminer le titre et le contenu de la notification
    operation_label = type_operation.replace("_", " ").capitalize()
    entite_label = entite_type.replace("_", " ").capitalize()
    
    titre = f"Approbation requise : {operation_label}"
    contenu = f"Une demande d'approbation pour {operation_label} sur {entite_label}"
    
    if titre_entite:
        contenu += f" '{titre_entite}'"
    
    if entite_id:
        contenu += f" (ID: {entite_id})"
    
    contenu += f" a été soumise et nécessite votre validation en tant que {approbateur_role}."
    
    # Préparation des données spécifiques à la notification
    data = NotificationData(
        demande_id=demande_id,
        type_operation=type_operation,
        entite_type=entite_type,
        entite_id=entite_id,
        titre_entite=titre_entite,
        details_supplementaires=details
    )
    
    # Créer les actions possibles pour la notification
    actions = [
        NotificationAction(
            label="Voir la demande",
            url=f"/finances/approbations/{demande_id}",
            method="GET"
        ),
        NotificationAction(
            label="Approuver",
            url=f"/api/approbations/{demande_id}",
            method="PUT",
            data={"statut": "approuvee"}
        ),
        NotificationAction(
            label="Rejeter",
            url=f"/api/approbations/{demande_id}",
            method="PUT",
            data={"statut": "rejetee", "raison_rejet": ""}
        )
    ]
    
    # Créer le destinataire basé sur le rôle d'approbateur
    # Note: Ceci suppose que les rôles ont des IDs dans le système
    # Pour un cas réel, il faudrait récupérer ces IDs depuis une base de données
    destinataires = [
        NotificationDestinataire(
            id=get_role_id(approbateur_role),
            type=TypeDestinataire.ROLE
        )
    ]
    
    # Créer la communication
    communication = CommunicationCreate(
        titre=titre,
        contenu=contenu,
        expediteur_id=1,  # ID du système/service
        expediteur_type=TypeExpediteur.SERVICE,
        priorite=PrioriteCommunication.HAUTE,
        destinataires=destinataires,
        pieces_jointes_ids=[]
    )
    
    # Créer la notification
    return NotificationCreate(
        communication=communication,
        type_notification=TypeNotification.APPROBATION_REQUISE,
        source_id=demande_id,
        source_type="demande_approbation",
        data=data.dict(exclude_none=True),
        actions=actions,
        est_automatique=True,
        tenant_id=tenant_id
    )

def creer_notification_approbation_traitee(
    demande_id: int,
    demandeur_id: int,
    approbateur_id: int,
    approbateur_role: str,
    type_operation: str,
    entite_type: str,
    statut: str,
    raison_rejet: Optional[str],
    tenant_id: str
) -> NotificationCreate:
    """
    Crée une notification pour informer qu'une demande d'approbation a été traitée
    
    Args:
        demande_id: ID de la demande d'approbation
        demandeur_id: ID de l'utilisateur qui a fait la demande
        approbateur_id: ID de l'utilisateur qui a traité la demande
        approbateur_role: Rôle de l'approbateur
        type_operation: Type d'opération concernée
        entite_type: Type d'entité concernée
        statut: Statut de la demande (approuvee/rejetee)
        raison_rejet: Raison du rejet si applicable
        tenant_id: ID du tenant
    
    Returns:
        Objet NotificationCreate prêt à être envoyé
    """
    # Déterminer le type de notification
    type_notif = TypeNotification.APPROBATION_APPROUVEE if statut == "approuvee" else TypeNotification.APPROBATION_REJETEE
    
    # Déterminer le titre et le contenu
    operation_label = type_operation.replace("_", " ").capitalize()
    action_label = "approuvée" if statut == "approuvee" else "rejetée"
    
    titre = f"Demande {action_label} : {operation_label}"
    contenu = f"Votre demande d'approbation pour {operation_label} a été {action_label} par un {approbateur_role}."
    
    if raison_rejet and statut == "rejetee":
        contenu += f"\n\nRaison: {raison_rejet}"
    
    # Données spécifiques
    data = NotificationData(
        demande_id=demande_id,
        type_operation=type_operation,
        entite_type=entite_type,
        details_supplementaires={
            "statut": statut,
            "raison_rejet": raison_rejet,
            "approbateur_role": approbateur_role
        }
    )
    
    # Actions possibles
    actions = [
        NotificationAction(
            label="Voir les détails",
            url=f"/finances/approbations/{demande_id}",
            method="GET"
        )
    ]
    
    # Destinataire (le demandeur)
    destinataires = [
        NotificationDestinataire(
            id=demandeur_id,
            type=TypeDestinataire.UTILISATEUR
        )
    ]
    
    # Créer la communication
    communication = CommunicationCreate(
        titre=titre,
        contenu=contenu,
        expediteur_id=approbateur_id,
        expediteur_type=TypeExpediteur.UTILISATEUR,
        priorite=PrioriteCommunication.NORMALE,
        destinataires=destinataires,
        pieces_jointes_ids=[]
    )
    
    # Créer la notification
    return NotificationCreate(
        communication=communication,
        type_notification=type_notif,
        source_id=demande_id,
        source_type="demande_approbation",
        data=data.dict(exclude_none=True),
        actions=actions,
        est_automatique=True,
        tenant_id=tenant_id
    )

def creer_notification_rappel_approbation(
    demande_id: int,
    demandeur_id: int,
    approbateur_role: str,
    type_operation: str,
    entite_type: str,
    date_demande: datetime,
    tenant_id: str
) -> NotificationCreate:
    """
    Crée une notification de rappel pour une demande d'approbation en attente
    
    Args:
        demande_id: ID de la demande d'approbation
        demandeur_id: ID de l'utilisateur qui a fait la demande
        approbateur_role: Rôle requis pour approuver
        type_operation: Type d'opération à approuver
        entite_type: Type d'entité concernée
        date_demande: Date de création de la demande
        tenant_id: ID du tenant
    
    Returns:
        Objet NotificationCreate prêt à être envoyé
    """
    # Calcul du temps écoulé depuis la demande
    maintenant = datetime.utcnow()
    delta = maintenant - date_demande
    jours_attente = delta.days
    
    # Déterminer le titre et le contenu
    operation_label = type_operation.replace("_", " ").capitalize()
    
    titre = f"RAPPEL: Approbation en attente depuis {jours_attente} jours"
    contenu = f"Une demande d'approbation pour {operation_label} est en attente de votre validation depuis {jours_attente} jours."
    
    # Données spécifiques
    data = NotificationData(
        demande_id=demande_id,
        type_operation=type_operation,
        entite_type=entite_type,
        details_supplementaires={
            "jours_attente": jours_attente,
            "date_demande": date_demande.isoformat()
        }
    )
    
    # Actions possibles
    actions = [
        NotificationAction(
            label="Voir la demande",
            url=f"/finances/approbations/{demande_id}",
            method="GET"
        ),
        NotificationAction(
            label="Approuver",
            url=f"/api/approbations/{demande_id}",
            method="PUT",
            data={"statut": "approuvee"}
        ),
        NotificationAction(
            label="Rejeter",
            url=f"/api/approbations/{demande_id}",
            method="PUT",
            data={"statut": "rejetee", "raison_rejet": ""}
        )
    ]
    
    # Destinataire (basé sur le rôle d'approbateur)
    destinataires = [
        NotificationDestinataire(
            id=get_role_id(approbateur_role),
            type=TypeDestinataire.ROLE
        )
    ]
    
    # Créer la communication
    communication = CommunicationCreate(
        titre=titre,
        contenu=contenu,
        expediteur_id=1,  # ID du système/service
        expediteur_type=TypeExpediteur.SERVICE,
        priorite=PrioriteCommunication.HAUTE,
        destinataires=destinataires,
        pieces_jointes_ids=[]
    )
    
    # Créer la notification
    return NotificationCreate(
        communication=communication,
        type_notification=TypeNotification.APPROBATION_RAPPEL,
        source_id=demande_id,
        source_type="demande_approbation",
        data=data.dict(exclude_none=True),
        actions=actions,
        est_automatique=True,
        tenant_id=tenant_id
    )

def get_role_id(role_name: str) -> int:
    """
    Obtient l'ID d'un rôle à partir de son nom
    Cette fonction devrait idéalement récupérer l'ID depuis une base de données
    Pour l'exemple, nous utilisons une map statique
    
    Args:
        role_name: Nom du rôle (ex: directeur, comptable, prefet)
    
    Returns:
        ID du rôle
    """
    # Map des rôles (à remplacer par une vraie récupération depuis la BDD)
    role_map = {
        "directeur": 101,
        "comptable": 102,
        "prefet": 103,
        "enseignant": 104,
        "eleve": 105,
        "parent": 106,
        "admin": 100
    }
    
    return role_map.get(role_name.lower(), 999)  # 999 comme valeur par défaut
