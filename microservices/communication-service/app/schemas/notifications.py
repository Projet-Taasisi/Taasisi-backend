"""
Schémas Pydantic pour les notifications consolidées.

Ce module contient tous les schémas pour la consolidation des notifications
depuis school-service et evaluation-service vers communication-service.
"""
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from enum import Enum

# Import des énumérations depuis les modèles
from ..models.communication import (
    TypeNotification,
    PrioriteNotification,
    StatutNotification,
    CanalCommunication,
    NiveauAlerte
)


class NotificationBase(BaseModel):
    """Schéma de base pour les notifications."""
    type_notification: TypeNotification
    titre: str = Field(..., max_length=200)
    message: str = Field(..., min_length=1)
    priorite: PrioriteNotification = PrioriteNotification.NORMALE
    niveau_alerte: Optional[NiveauAlerte] = None
    donnees_contexte: Optional[Dict[str, Any]] = None
    destinataire_principal_id: str = Field(..., max_length=100)
    destinataire_principal_type: str = Field(..., max_length=20)
    canal_prefere: Optional[CanalCommunication] = None
    necessite_action: bool = False
    action_requise: Optional[str] = Field(None, max_length=100)


class NotificationCreate(NotificationBase):
    """Schéma pour la création d'une notification."""
    tenant_id: str = Field(..., max_length=50)
    service_origine: str = Field(..., max_length=50)
    entite_source_id: Optional[str] = Field(None, max_length=100)
    entite_source_type: Optional[str] = Field(None, max_length=50)
    
    @validator('service_origine')
    def validate_service_origine(cls, v):
        """Valider que le service d'origine est autorisé."""
        services_autorises = [
            'school-service', 'evaluation-service', 'communication-service',
            'comptabilite-service', 'discipline-service'
        ]
        if v not in services_autorises:
            raise ValueError(f'Service non autorisé: {v}')
        return v


class NotificationUpdate(BaseModel):
    """Schéma pour la mise à jour d'une notification."""
    statut: Optional[StatutNotification] = None
    date_lecture: Optional[datetime] = None
    date_traitement: Optional[datetime] = None
    traite_par: Optional[str] = Field(None, max_length=100)
    commentaire_traitement: Optional[str] = None
    canaux_envoyes: Optional[str] = Field(None, max_length=200)


class Notification(NotificationBase):
    """Schéma pour la réponse notification."""
    id: int
    tenant_id: str
    service_origine: str
    entite_source_id: Optional[str] = None
    entite_source_type: Optional[str] = None
    statut: StatutNotification
    date_creation: datetime
    date_envoi: Optional[datetime] = None
    date_lecture: Optional[datetime] = None
    date_traitement: Optional[datetime] = None
    canaux_envoyes: Optional[str] = None
    traite_par: Optional[str] = None
    commentaire_traitement: Optional[str] = None
    
    class Config:
        orm_mode = True


class NotificationDetail(Notification):
    """Schéma détaillé pour une notification avec historique."""
    historique: List['HistoriqueNotification'] = []
    
    class Config:
        orm_mode = True


class NotificationList(BaseModel):
    """Schéma pour une liste paginée de notifications."""
    total: int
    items: List[Notification]
    page: int = 1
    size: int = 50
    pages: int


# Schémas pour les templates de notifications
class TemplateNotificationBase(BaseModel):
    """Schéma de base pour les templates de notifications."""
    nom: str = Field(..., max_length=100)
    type_notification: TypeNotification
    service_origine: str = Field(..., max_length=50)
    titre_template: str = Field(..., max_length=200)
    message_template: str = Field(..., min_length=1)
    variables_disponibles: Optional[Dict[str, str]] = None
    canal_prefere: CanalCommunication
    priorite_defaut: PrioriteNotification = PrioriteNotification.NORMALE
    necessite_action_defaut: bool = False


class TemplateNotificationCreate(TemplateNotificationBase):
    """Schéma pour la création d'un template de notification."""
    tenant_id: str = Field(..., max_length=50)
    cree_par: str = Field(..., max_length=100)


class TemplateNotificationUpdate(BaseModel):
    """Schéma pour la mise à jour d'un template de notification."""
    nom: Optional[str] = Field(None, max_length=100)
    titre_template: Optional[str] = Field(None, max_length=200)
    message_template: Optional[str] = None
    variables_disponibles: Optional[Dict[str, str]] = None
    canal_prefere: Optional[CanalCommunication] = None
    priorite_defaut: Optional[PrioriteNotification] = None
    necessite_action_defaut: Optional[bool] = None
    est_actif: Optional[bool] = None


class TemplateNotification(TemplateNotificationBase):
    """Schéma pour la réponse template de notification."""
    id: int
    tenant_id: str
    est_actif: bool
    date_creation: datetime
    date_modification: datetime
    cree_par: str
    
    class Config:
        orm_mode = True


# Schémas pour l'historique des notifications
class HistoriqueNotificationBase(BaseModel):
    """Schéma de base pour l'historique des notifications."""
    action: str = Field(..., max_length=50)
    ancien_statut: Optional[str] = Field(None, max_length=50)
    nouveau_statut: Optional[str] = Field(None, max_length=50)
    details_action: Optional[str] = None
    donnees_supplementaires: Optional[Dict[str, Any]] = None


class HistoriqueNotificationCreate(HistoriqueNotificationBase):
    """Schéma pour la création d'un historique de notification."""
    notification_id: int
    tenant_id: str = Field(..., max_length=50)
    effectue_par: str = Field(..., max_length=100)


class HistoriqueNotification(HistoriqueNotificationBase):
    """Schéma pour la réponse historique de notification."""
    id: int
    notification_id: int
    tenant_id: str
    date_action: datetime
    effectue_par: str
    
    class Config:
        orm_mode = True


# Schémas pour la configuration des notifications
class ConfigurationNotificationsBase(BaseModel):
    """Schéma de base pour la configuration des notifications."""
    notifications_actives: bool = True
    
    # Seuils pour absences répétées
    seuil_absences_modere: int = Field(3, ge=1, le=10)
    seuil_absences_eleve: int = Field(5, ge=1, le=15)
    seuil_absences_critique: int = Field(7, ge=1, le=20)
    periode_analyse_absences: int = Field(7, ge=1, le=30)
    
    # Seuils pour taux de présence
    seuil_taux_modere: float = Field(80.0, ge=0.0, le=100.0)
    seuil_taux_eleve: float = Field(70.0, ge=0.0, le=100.0)
    seuil_taux_critique: float = Field(60.0, ge=0.0, le=100.0)
    periode_analyse_taux: int = Field(30, ge=1, le=90)
    
    # Seuils pour retards fréquents
    seuil_retards_modere: int = Field(3, ge=1, le=10)
    seuil_retards_eleve: int = Field(5, ge=1, le=15)
    seuil_retards_critique: int = Field(8, ge=1, le=20)
    periode_analyse_retards: int = Field(7, ge=1, le=30)
    
    # Configuration des canaux
    canal_defaut_parents: str = Field("app,email", max_length=100)
    canal_defaut_administration: str = Field("app,email", max_length=100)
    canal_defaut_enseignants: str = Field("app", max_length=100)


class ConfigurationNotificationsCreate(ConfigurationNotificationsBase):
    """Schéma pour la création d'une configuration de notifications."""
    tenant_id: str = Field(..., max_length=50)


class ConfigurationNotificationsUpdate(BaseModel):
    """Schéma pour la mise à jour d'une configuration de notifications."""
    notifications_actives: Optional[bool] = None
    seuil_absences_modere: Optional[int] = Field(None, ge=1, le=10)
    seuil_absences_eleve: Optional[int] = Field(None, ge=1, le=15)
    seuil_absences_critique: Optional[int] = Field(None, ge=1, le=20)
    periode_analyse_absences: Optional[int] = Field(None, ge=1, le=30)
    seuil_taux_modere: Optional[float] = Field(None, ge=0.0, le=100.0)
    seuil_taux_eleve: Optional[float] = Field(None, ge=0.0, le=100.0)
    seuil_taux_critique: Optional[float] = Field(None, ge=0.0, le=100.0)
    periode_analyse_taux: Optional[int] = Field(None, ge=1, le=90)
    seuil_retards_modere: Optional[int] = Field(None, ge=1, le=10)
    seuil_retards_eleve: Optional[int] = Field(None, ge=1, le=15)
    seuil_retards_critique: Optional[int] = Field(None, ge=1, le=20)
    periode_analyse_retards: Optional[int] = Field(None, ge=1, le=30)
    canal_defaut_parents: Optional[str] = Field(None, max_length=100)
    canal_defaut_administration: Optional[str] = Field(None, max_length=100)
    canal_defaut_enseignants: Optional[str] = Field(None, max_length=100)
    modifie_par: Optional[str] = Field(None, max_length=100)


class ConfigurationNotifications(ConfigurationNotificationsBase):
    """Schéma pour la réponse configuration de notifications."""
    id: int
    tenant_id: str
    date_creation: datetime
    date_modification: Optional[datetime] = None
    modifie_par: Optional[str] = None
    
    class Config:
        orm_mode = True


# Schémas pour les préférences utilisateur
class PreferenceNotificationUtilisateurBase(BaseModel):
    """Schéma de base pour les préférences de notification utilisateur."""
    type_notification: TypeNotification
    recevoir_app: bool = True
    recevoir_email: bool = True
    recevoir_sms: bool = False
    recevoir_push: bool = True
    frequence_resume: str = Field("quotidien", max_length=20)
    heure_envoi_resume: str = Field("18:00", max_length=5)


class PreferenceNotificationUtilisateurCreate(
    PreferenceNotificationUtilisateurBase
):
    """Schéma pour la création d'une préférence de notification utilisateur."""
    tenant_id: str = Field(..., max_length=50)
    utilisateur_id: str = Field(..., max_length=100)


class PreferenceNotificationUtilisateurUpdate(BaseModel):
    """Schéma pour la mise à jour d'une préférence utilisateur."""
    recevoir_app: Optional[bool] = None
    recevoir_email: Optional[bool] = None
    recevoir_sms: Optional[bool] = None
    recevoir_push: Optional[bool] = None
    frequence_resume: Optional[str] = Field(None, max_length=20)
    heure_envoi_resume: Optional[str] = Field(None, max_length=5)


class PreferenceNotificationUtilisateur(PreferenceNotificationUtilisateurBase):
    """Schéma pour la réponse préférence de notification utilisateur."""
    id: int
    tenant_id: str
    utilisateur_id: str
    date_creation: datetime
    date_modification: Optional[datetime] = None
    
    class Config:
        orm_mode = True


# Schémas spécialisés pour les notifications consolidées
class NotificationAbsenceRepetee(BaseModel):
    """Schéma pour les notifications d'absences répétées."""
    eleve_id: str
    eleve_nom: str
    classe_nom: str
    nombre_absences: int
    periode_jours: int
    absences_justifiees: int
    absences_non_justifiees: int
    niveau_alerte: NiveauAlerte
    derniere_absence: datetime
    taux_presence: float


class NotificationTauxPresenceCritique(BaseModel):
    """Schéma pour les notifications de taux de présence critique."""
    classe_id: int
    classe_nom: str
    taux_presence: float
    seuil_critique: float
    nombre_eleves_total: int
    nombre_eleves_critiques: int
    periode_analyse: int
    niveau_alerte: NiveauAlerte


class NotificationIncidentDisciplinaire(BaseModel):
    """Schéma pour les notifications d'incidents disciplinaires."""
    incident_id: int
    eleve_id: str
    eleve_nom: str
    classe_nom: str
    type_incident: str
    gravite: str
    description: str
    date_incident: datetime
    signale_par: str
    necessite_sanction: bool


class NotificationBulletinDisponible(BaseModel):
    """Schéma pour les notifications de bulletins disponibles."""
    bulletin_id: int
    eleve_id: str
    eleve_nom: str
    classe_nom: str
    periode: str
    moyenne_generale: float
    rang: Optional[int] = None
    date_publication: datetime


class NotificationFraisImpaye(BaseModel):
    """Schéma pour les notifications de frais impayés."""
    eleve_id: str
    eleve_nom: str
    classe_nom: str
    montant_du: float
    date_echeance: datetime
    jours_retard: int
    type_frais: str
    reference_facture: str


# Schémas pour les statistiques et rapports
class StatistiquesNotifications(BaseModel):
    """Schéma pour les statistiques des notifications."""
    total_notifications: int
    notifications_par_type: Dict[str, int]
    notifications_par_statut: Dict[str, int]
    notifications_par_priorite: Dict[str, int]
    taux_lecture: float
    taux_traitement: float
    temps_moyen_traitement: Optional[float] = None  # en heures


class RapportNotifications(BaseModel):
    """Schéma pour les rapports de notifications."""
    periode_debut: datetime
    periode_fin: datetime
    tenant_id: str
    statistiques: StatistiquesNotifications
    notifications_critiques: List[Notification]
    notifications_non_traitees: List[Notification]
    tendances: Dict[str, Any]


# Mise à jour des références forward
NotificationDetail.update_forward_refs()
