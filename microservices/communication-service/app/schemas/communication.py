"""
Schémas Pydantic pour la gestion des communications, notifications et événements scolaires
"""
from pydantic import BaseModel, Field, validator, root_validator
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, date
from enum import Enum

class TypeCommunication(str, Enum):
    """Types de communications dans le système"""
    NOTIFICATION = "notification"  # Notification simple
    COMMUNIQUE = "communique"      # Communiqué officiel
    EVENEMENT = "evenement"        # Événement scolaire
    MESSAGE = "message"            # Message direct

class StatutCommunication(str, Enum):
    """Statuts possibles pour une communication"""
    BROUILLON = "brouillon"        # En cours de rédaction
    PROGRAMME = "programme"        # Programmé pour envoi ultérieur
    ENVOYE = "envoye"              # Envoyé aux destinataires
    ANNULE = "annule"              # Annulé avant envoi
    ARCHIVE = "archive"            # Archivé après envoi

class PrioriteCommunication(str, Enum):
    """Niveaux de priorité pour les communications"""
    BASSE = "basse"
    NORMALE = "normale"
    HAUTE = "haute"
    URGENTE = "urgente"

class PorteeCommunication(str, Enum):
    """Portée de la communication"""
    ECOLE = "ecole"               # Toute l'école
    CLASSE = "classe"             # Une classe spécifique
    ELEVE = "eleve"               # Un élève spécifique
    PARENT = "parent"             # Un parent spécifique
    ENSEIGNANT = "enseignant"     # Un enseignant spécifique
    PERSONNEL = "personnel"       # Personnel administratif
    GROUPE = "groupe"             # Groupe personnalisé

class TypeNotification(str, Enum):
    """Types de notifications dans le système"""
    ABSENCE = "absence"               # Notification d'absence
    RETARD = "retard"                 # Notification de retard
    COMPORTEMENT = "comportement"     # Notification de comportement
    ACADEMIQUE = "academique"         # Notification académique (notes, etc.)
    PAIEMENT = "paiement"             # Notification de paiement
    EVENEMENT = "evenement"           # Notification d'événement
    GENERAL = "general"               # Notification générale

# Schémas pour les pièces jointes
class PieceJointeBase(BaseModel):
    """Schéma de base pour les pièces jointes"""
    nom_fichier: str
    type_fichier: str
    taille: int
    url: str

class PieceJointeCreate(PieceJointeBase):
    """Schéma pour la création d'une pièce jointe"""
    tenant_id: str

class PieceJointe(PieceJointeBase):
    """Schéma pour la réponse pièce jointe"""
    id: int
    cree_le: datetime
    tenant_id: str
    
    class Config:
        orm_mode = True

# Schémas pour les destinataires
class DestinataireBase(BaseModel):
    """Schéma pour un destinataire d'une communication"""
    groupe_id: int
    type_destinataire: str

class Destinataire(DestinataireBase):
    """Schéma pour la réponse destinataire"""
    communication_id: int
    tenant_id: str
    
    class Config:
        orm_mode = True

# Schémas pour les communications
class CommunicationBase(BaseModel):
    """Schéma de base pour les communications"""
    type: TypeCommunication
    titre: str
    contenu: str
    expediteur_id: int
    expediteur_type: str
    portee: PorteeCommunication = PorteeCommunication.ECOLE
    priorite: PrioriteCommunication = PrioriteCommunication.NORMALE
    statut: StatutCommunication = StatutCommunication.BROUILLON
    date_programmee: Optional[datetime] = None
    necessite_signature: bool = False
    donnees_supplementaires: Optional[Dict[str, Any]] = None

class CommunicationCreate(CommunicationBase):
    """Schéma pour la création d'une communication"""
    tenant_id: str
    destinataires: List[DestinataireBase] = []
    pieces_jointes_ids: List[int] = []

class CommunicationUpdate(BaseModel):
    """Schéma pour la mise à jour d'une communication"""
    titre: Optional[str] = None
    contenu: Optional[str] = None
    portee: Optional[PorteeCommunication] = None
    priorite: Optional[PrioriteCommunication] = None
    statut: Optional[StatutCommunication] = None
    date_programmee: Optional[datetime] = None
    necessite_signature: Optional[bool] = None
    donnees_supplementaires: Optional[Dict[str, Any]] = None

class Communication(CommunicationBase):
    """Schéma pour la réponse communication"""
    id: int
    date_creation: datetime
    date_modification: datetime
    date_envoi: Optional[datetime] = None
    tenant_id: str
    
    class Config:
        orm_mode = True

class CommunicationDetail(Communication):
    """Schéma détaillé pour une communication avec les relations"""
    pieces_jointes: List[PieceJointe] = []
    destinataires: List[Dict[str, Any]] = []
    statistiques: Optional[Dict[str, Any]] = None
    
    class Config:
        orm_mode = True

# Schémas pour les réceptions
class ReceptionCommunicationBase(BaseModel):
    """Schéma de base pour les réceptions de communication"""
    communication_id: int
    destinataire_id: int
    destinataire_type: str
    canal_envoi: str
    statut_envoi: str = "envoye"

class ReceptionCommunicationCreate(ReceptionCommunicationBase):
    """Schéma pour la création d'une réception de communication"""
    tenant_id: str

class ReceptionCommunication(ReceptionCommunicationBase):
    """Schéma pour la réponse réception de communication"""
    id: int
    date_envoi: datetime
    date_lecture: Optional[datetime] = None
    est_lu: bool
    tenant_id: str
    
    class Config:
        orm_mode = True

# Schémas pour les signatures
class SignatureCommunicationBase(BaseModel):
    """Schéma de base pour les signatures de communication"""
    communication_id: int
    parent_id: int
    eleve_id: int
    commentaire: Optional[str] = None

class SignatureCommunicationCreate(SignatureCommunicationBase):
    """Schéma pour la création d'une signature de communication"""
    tenant_id: str

class SignatureCommunication(SignatureCommunicationBase):
    """Schéma pour la réponse signature de communication"""
    id: int
    date_signature: datetime
    tenant_id: str
    
    class Config:
        orm_mode = True

# Schémas pour les événements
class EvenementBase(BaseModel):
    """Schéma de base pour les événements"""
    titre: str
    description: str
    lieu: str
    date_debut: datetime
    date_fin: datetime
    type_evenement: str
    organisateur_id: int
    est_journee_entiere: bool = False
    est_recurrent: bool = False
    regles_recurrence: Optional[Dict[str, Any]] = None
    rappels: Optional[Dict[str, Any]] = None

class EvenementCreate(EvenementBase):
    """Schéma pour la création d'un événement"""
    communication: CommunicationCreate
    tenant_id: str

class EvenementUpdate(BaseModel):
    """Schéma pour la mise à jour d'un événement"""
    titre: Optional[str] = None
    description: Optional[str] = None
    lieu: Optional[str] = None
    date_debut: Optional[datetime] = None
    date_fin: Optional[datetime] = None
    type_evenement: Optional[str] = None
    est_journee_entiere: Optional[bool] = None
    est_recurrent: Optional[bool] = None
    regles_recurrence: Optional[Dict[str, Any]] = None
    rappels: Optional[Dict[str, Any]] = None

class Evenement(EvenementBase):
    """Schéma pour la réponse événement"""
    id: int
    communication_id: int
    tenant_id: str
    
    class Config:
        orm_mode = True

class EvenementDetail(Evenement):
    """Schéma détaillé pour un événement avec sa communication associée"""
    communication: CommunicationDetail
    
    class Config:
        orm_mode = True

# Schémas pour les communiqués
class CommuniqueBase(BaseModel):
    """Schéma de base pour les communiqués"""
    reference: Optional[str] = None
    categorie: str
    est_publie_site: bool = False
    mots_cles: Optional[str] = None
    date_effet: Optional[date] = None
    date_expiration: Optional[date] = None

class CommuniqueCreate(CommuniqueBase):
    """Schéma pour la création d'un communiqué"""
    communication: CommunicationCreate
    tenant_id: str

class CommuniqueUpdate(BaseModel):
    """Schéma pour la mise à jour d'un communiqué"""
    reference: Optional[str] = None
    categorie: Optional[str] = None
    est_publie_site: Optional[bool] = None
    mots_cles: Optional[str] = None
    date_effet: Optional[date] = None
    date_expiration: Optional[date] = None

class Communique(CommuniqueBase):
    """Schéma pour la réponse communiqué"""
    id: int
    communication_id: int
    tenant_id: str
    
    class Config:
        orm_mode = True

class CommuniqueDetail(Communique):
    """Schéma détaillé pour un communiqué avec sa communication associée"""
    communication: CommunicationDetail
    
    class Config:
        orm_mode = True

# Schémas pour les notifications
class NotificationBase(BaseModel):
    """Schéma de base pour les notifications"""
    type_notification: TypeNotification
    source_id: Optional[int] = None
    source_type: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    actions: Optional[List[Dict[str, Any]]] = None
    est_automatique: bool = False

class NotificationCreate(NotificationBase):
    """Schéma pour la création d'une notification"""
    communication: CommunicationCreate
    tenant_id: str

class NotificationBatchCreate(BaseModel):
    """Schéma pour la création en lot de notifications"""
    type_notification: TypeNotification
    destinataires: List[Dict[str, Any]]
    titre: str
    contenu: str
    data: Optional[Dict[str, Any]] = None
    actions: Optional[List[Dict[str, Any]]] = None
    priorite: PrioriteCommunication = PrioriteCommunication.NORMALE
    expediteur_id: int
    expediteur_type: str
    tenant_id: str

class NotificationUpdate(BaseModel):
    """Schéma pour la mise à jour d'une notification"""
    data: Optional[Dict[str, Any]] = None
    actions: Optional[List[Dict[str, Any]]] = None

class Notification(NotificationBase):
    """Schéma pour la réponse notification"""
    id: int
    communication_id: int
    tenant_id: str
    
    class Config:
        orm_mode = True

class NotificationDetail(Notification):
    """Schéma détaillé pour une notification avec sa communication associée"""
    communication: CommunicationDetail
    
    class Config:
        orm_mode = True

# Schémas pour les messages directs
class MessageDirectBase(BaseModel):
    """Schéma de base pour les messages directs"""
    conversation_id: str
    expediteur_id: int
    destinataire_id: int
    contenu: str

class MessageDirectCreate(MessageDirectBase):
    """Schéma pour la création d'un message direct"""
    communication: CommunicationCreate
    tenant_id: str
    
    @root_validator
    def set_communication_fields(cls, values):
        """Définir automatiquement les champs de la communication"""
        if "communication" in values:
            comm = values["communication"]
            comm.type = TypeCommunication.MESSAGE
            comm.expediteur_id = values.get("expediteur_id")
            comm.expediteur_type = "utilisateur"  # Par défaut
            comm.portee = PorteeCommunication.ELEVE if values.get("destinataire_type") == "eleve" else PorteeCommunication.PARENT
            comm.titre = f"Message à {values.get('destinataire_id')}"
            comm.contenu = values.get("contenu", "")
        return values

class MessageDirectUpdate(BaseModel):
    """Schéma pour la mise à jour d'un message direct"""
    est_lu: Optional[bool] = None
    date_lecture: Optional[datetime] = None

class MessageDirect(MessageDirectBase):
    """Schéma pour la réponse message direct"""
    id: int
    communication_id: int
    est_lu: bool
    date_lecture: Optional[datetime] = None
    tenant_id: str
    
    class Config:
        orm_mode = True

class MessageDirectDetail(MessageDirect):
    """Schéma détaillé pour un message direct avec sa communication associée"""
    communication: CommunicationDetail
    
    class Config:
        orm_mode = True

class MessageDirectList(BaseModel):
    """Schéma pour une liste paginée de messages directs"""
    total: int
    items: List[MessageDirectDetail]
    
    class Config:
        orm_mode = True

# Schémas pour les préférences de notification
class PreferenceNotificationBase(BaseModel):
    """Schéma de base pour les préférences de notification"""
    utilisateur_id: int
    type_notification: TypeNotification
    recevoir_app: bool = True
    recevoir_email: bool = True
    recevoir_sms: bool = False
    est_actif: bool = True

class PreferenceNotificationCreate(PreferenceNotificationBase):
    """Schéma pour la création d'une préférence de notification"""
    tenant_id: str

class PreferenceNotificationUpdate(BaseModel):
    """Schéma pour la mise à jour d'une préférence de notification"""
    recevoir_app: Optional[bool] = None
    recevoir_email: Optional[bool] = None
    recevoir_sms: Optional[bool] = None
    est_actif: Optional[bool] = None

class PreferenceNotification(PreferenceNotificationBase):
    """Schéma pour la réponse préférence de notification"""
    id: int
    tenant_id: str
    
    class Config:
        orm_mode = True

# Schémas pour les modèles de message
class ModeleMessageBase(BaseModel):
    """Schéma de base pour les modèles de message"""
    nom: str
    description: Optional[str] = None
    contenu: str
    type: TypeCommunication
    categorie: str
    est_actif: bool = True

class ModeleMessageCreate(ModeleMessageBase):
    """Schéma pour la création d'un modèle de message"""
    cree_par: int
    tenant_id: str

class ModeleMessageUpdate(BaseModel):
    """Schéma pour la mise à jour d'un modèle de message"""
    nom: Optional[str] = None
    description: Optional[str] = None
    contenu: Optional[str] = None
    categorie: Optional[str] = None
    est_actif: Optional[bool] = None

class ModeleMessage(ModeleMessageBase):
    """Schéma pour la réponse modèle de message"""
    id: int
    cree_par: int
    cree_le: datetime
    modifie_le: datetime
    tenant_id: str
    
    class Config:
        orm_mode = True
