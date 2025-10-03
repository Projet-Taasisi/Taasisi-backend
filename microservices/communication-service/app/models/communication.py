"""
Modèles SQLAlchemy pour la gestion des communications et notifications.

Ce module contient tous les modèles pour la consolidation des notifications
depuis school-service et evaluation-service vers communication-service.
"""
from sqlalchemy import (
    Column, Integer, String, Boolean, ForeignKey, DateTime, Enum,
    Text, Table, JSON, Float
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from ..db.database import Base


class TypeNotification(enum.Enum):
    """Types de notifications dans le système consolidé."""
    # Notifications de présence (depuis school-service)
    ABSENCE = "absence"
    ABSENCE_REPETEE = "absence_repetee"
    RETARD = "retard"
    RETARD_FREQUENT = "retard_frequent"
    TAUX_PRESENCE_CRITIQUE = "taux_presence_critique"
    
    # Notifications disciplinaires (depuis school-service)
    INCIDENT_DISCIPLINAIRE = "incident_disciplinaire"
    SANCTION_APPLIQUEE = "sanction_appliquee"
    COMPORTEMENT_PREOCCUPANT = "comportement_preoccupant"
    
    # Notifications académiques (depuis evaluation-service)
    NOTE_SAISIE = "note_saisie"
    BULLETIN_DISPONIBLE = "bulletin_disponible"
    EVALUATION_PROGRAMMEE = "evaluation_programmee"
    BAISSE_PERFORMANCE = "baisse_performance"
    VALIDATION_REQUISE = "validation_requise"
    
    # Notifications financières
    FRAIS_IMPAYE = "frais_impaye"
    PAIEMENT_RECU = "paiement_recu"
    
    # Notifications générales
    EVENEMENT = "evenement"
    COMMUNIQUE = "communique"
    GENERAL = "general"
    SYSTEME = "systeme"


class PrioriteNotification(enum.Enum):
    """Niveaux de priorité pour les notifications."""
    BASSE = "basse"
    NORMALE = "normale"
    HAUTE = "haute"
    URGENTE = "urgente"


class StatutNotification(enum.Enum):
    """Statuts de traitement des notifications."""
    NOUVELLE = "nouvelle"
    EN_ATTENTE = "en_attente"
    ENVOYEE = "envoyee"
    LUE = "lue"
    TRAITEE = "traitee"
    IGNOREE = "ignoree"
    ECHEC = "echec"


class CanalCommunication(enum.Enum):
    """Canaux de communication disponibles."""
    APP = "app"                    # Application mobile/web
    EMAIL = "email"                # Email
    SMS = "sms"                    # SMS
    PUSH = "push"                  # Notification push
    WHATSAPP = "whatsapp"          # WhatsApp Business API


class NiveauAlerte(enum.Enum):
    """Niveaux d'alerte pour les notifications critiques."""
    MODERE = "modere"
    ELEVE = "eleve"
    CRITIQUE = "critique"


# Tables d'association pour les notifications
destinataires_notification = Table(
    "destinataires_notification",
    Base.metadata,
    Column("notification_id", Integer, ForeignKey("notifications.id"), 
           primary_key=True),
    Column("destinataire_id", String(100), primary_key=True),
    Column("type_destinataire", String(20), nullable=False),
    Column("tenant_id", String(50), nullable=False, index=True)
)


class Notification(Base):
    """
    Modèle principal pour toutes les notifications consolidées.
    
    Ce modèle centralise toutes les notifications provenant des différents
    microservices (school-service, evaluation-service, etc.).
    """
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Type et classification
    type_notification = Column(Enum(TypeNotification), nullable=False)
    priorite = Column(
        Enum(PrioriteNotification), 
        default=PrioriteNotification.NORMALE
    )
    niveau_alerte = Column(Enum(NiveauAlerte), nullable=True)
    
    # Contenu de la notification
    titre = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    donnees_contexte = Column(JSON, nullable=True)
    
    # Métadonnées de source
    service_origine = Column(String(50), nullable=False)
    entite_source_id = Column(String(100), nullable=True)
    entite_source_type = Column(String(50), nullable=True)
    
    # Destinataires
    destinataire_principal_id = Column(String(100), nullable=False)
    destinataire_principal_type = Column(String(20), nullable=False)
    
    # Statut et traitement
    statut = Column(
        Enum(StatutNotification), 
        default=StatutNotification.NOUVELLE
    )
    date_creation = Column(DateTime, default=func.now(), nullable=False)
    date_envoi = Column(DateTime, nullable=True)
    date_lecture = Column(DateTime, nullable=True)
    date_traitement = Column(DateTime, nullable=True)
    
    # Canaux de communication
    canaux_envoyes = Column(String(200), nullable=True)
    canal_prefere = Column(Enum(CanalCommunication), nullable=True)
    
    # Suivi et actions
    necessite_action = Column(Boolean, default=False)
    action_requise = Column(String(100), nullable=True)
    traite_par = Column(String(100), nullable=True)
    commentaire_traitement = Column(Text, nullable=True)
    
    # Relations
    historique = relationship(
        "HistoriqueNotification", 
        back_populates="notification",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return (
            f"<Notification(id={self.id}, "
            f"type={self.type_notification}, "
            f"statut={self.statut})>"
        )


class TemplateNotification(Base):
    """
    Templates pour la génération automatique de notifications.
    
    Permet de standardiser les messages selon le type de notification.
    """
    __tablename__ = "templates_notifications"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Identification du template
    nom = Column(String(100), nullable=False)
    type_notification = Column(Enum(TypeNotification), nullable=False)
    service_origine = Column(String(50), nullable=False)
    
    # Contenu du template
    titre_template = Column(String(200), nullable=False)
    message_template = Column(Text, nullable=False)
    variables_disponibles = Column(JSON, nullable=True)
    
    # Configuration
    canal_prefere = Column(Enum(CanalCommunication), nullable=False)
    priorite_defaut = Column(
        Enum(PrioriteNotification), 
        default=PrioriteNotification.NORMALE
    )
    necessite_action_defaut = Column(Boolean, default=False)
    
    # Métadonnées
    est_actif = Column(Boolean, default=True)
    date_creation = Column(DateTime, default=func.now())
    date_modification = Column(
        DateTime, default=func.now(), onupdate=func.now()
    )
    cree_par = Column(String(100), nullable=False)
    
    def __repr__(self):
        return (
            f"<TemplateNotification(id={self.id}, "
            f"nom={self.nom}, "
            f"type={self.type_notification})>"
        )


class HistoriqueNotification(Base):
    """
    Historique des actions sur les notifications.
    
    Permet un audit complet des traitements et modifications.
    """
    __tablename__ = "historique_notifications"

    id = Column(Integer, primary_key=True, index=True)
    notification_id = Column(
        Integer, 
        ForeignKey("notifications.id"), 
        nullable=False, 
        index=True
    )
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Action effectuée
    action = Column(String(50), nullable=False)
    ancien_statut = Column(String(50), nullable=True)
    nouveau_statut = Column(String(50), nullable=True)
    
    # Métadonnées de l'action
    date_action = Column(DateTime, default=func.now(), nullable=False)
    effectue_par = Column(String(100), nullable=False)
    details_action = Column(Text, nullable=True)
    donnees_supplementaires = Column(JSON, nullable=True)
    
    # Relations
    notification = relationship("Notification", back_populates="historique")
    
    def __repr__(self):
        return (
            f"<HistoriqueNotification(id={self.id}, "
            f"notification_id={self.notification_id}, "
            f"action={self.action})>"
        )


class ConfigurationNotifications(Base):
    """
    Configuration des notifications par école/tenant.
    
    Permet de personnaliser les seuils et comportements.
    """
    __tablename__ = "configuration_notifications"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, unique=True, index=True)
    
    # Configuration générale
    notifications_actives = Column(Boolean, default=True)
    
    # Seuils pour absences répétées
    seuil_absences_modere = Column(Integer, default=3)
    seuil_absences_eleve = Column(Integer, default=5)
    seuil_absences_critique = Column(Integer, default=7)
    periode_analyse_absences = Column(Integer, default=7)  # jours
    
    # Seuils pour taux de présence
    seuil_taux_modere = Column(Float, default=80.0)
    seuil_taux_eleve = Column(Float, default=70.0)
    seuil_taux_critique = Column(Float, default=60.0)
    periode_analyse_taux = Column(Integer, default=30)  # jours
    
    # Seuils pour retards fréquents
    seuil_retards_modere = Column(Integer, default=3)
    seuil_retards_eleve = Column(Integer, default=5)
    seuil_retards_critique = Column(Integer, default=8)
    periode_analyse_retards = Column(Integer, default=7)  # jours
    
    # Configuration des canaux
    canal_defaut_parents = Column(String(100), default="app,email")
    canal_defaut_administration = Column(String(100), default="app,email")
    canal_defaut_enseignants = Column(String(100), default="app")
    
    # Métadonnées
    date_creation = Column(DateTime, default=func.now())
    date_modification = Column(DateTime, nullable=True)
    modifie_par = Column(String(100), nullable=True)
    
    def __repr__(self):
        return (
            f"<ConfigurationNotifications(tenant_id={self.tenant_id}, "
            f"actives={self.notifications_actives})>"
        )


class PreferenceNotificationUtilisateur(Base):
    """
    Préférences de notification par utilisateur.
    
    Permet aux utilisateurs de personnaliser leurs notifications.
    """
    __tablename__ = "preferences_notifications_utilisateurs"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    utilisateur_id = Column(String(100), nullable=False, index=True)
    
    # Préférences par type de notification
    type_notification = Column(Enum(TypeNotification), nullable=False)
    recevoir_app = Column(Boolean, default=True)
    recevoir_email = Column(Boolean, default=True)
    recevoir_sms = Column(Boolean, default=False)
    recevoir_push = Column(Boolean, default=True)
    
    # Fréquence et timing
    frequence_resume = Column(String(20), default="quotidien")
    heure_envoi_resume = Column(String(5), default="18:00")
    
    # Métadonnées
    date_creation = Column(DateTime, default=func.now())
    date_modification = Column(DateTime, nullable=True)
    
    def __repr__(self):
        return (
            f"<PreferenceNotificationUtilisateur("
            f"utilisateur_id={self.utilisateur_id}, "
            f"type={self.type_notification})>"
        )
