"""
Modèles pour la gestion avancée des préférences utilisateur.
"""
from sqlalchemy import Column, Integer, String, DateTime, Text, JSON, Boolean, Time
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime, time
import enum

from .base import Base


class PreferencesNotificationAvancees(Base):
    """
    Préférences avancées de notification par utilisateur et tenant.
    
    Permet une personnalisation fine des notifications selon les canaux,
    horaires, types et fréquences préférés.
    """
    __tablename__ = "preferences_notification_avancees"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    utilisateur_id = Column(String(100), nullable=False, index=True)
    
    # Canaux de notification préférés (JSON array)
    canaux_preferes = Column(JSON, nullable=False, default=["EMAIL"])  # EMAIL, SMS, PUSH, WHATSAPP
    
    # Horaires de notification
    heure_debut_notifications = Column(Time, default=time(7, 0), nullable=False)  # 07:00
    heure_fin_notifications = Column(Time, default=time(22, 0), nullable=False)   # 22:00
    notifications_weekend = Column(Boolean, default=False, nullable=False)
    
    # Préférences par type de notification (JSON)
    preferences_par_type = Column(JSON, nullable=False, default={})
    # Exemple: {"ABSENCE": {"canal": "SMS", "immediat": true}, "BULLETIN": {"canal": "EMAIL", "digest": true}}
    
    # Fréquence des notifications groupées
    digest_quotidien = Column(Boolean, default=False, nullable=False)
    heure_digest = Column(Time, default=time(18, 0), nullable=True)  # 18:00
    
    # Seuils d'alerte
    seuil_notifications_critiques = Column(Integer, default=3, nullable=False)  # Nb max notifications critiques/jour
    
    # Langue préférée
    langue_preferee = Column(String(5), default="fr", nullable=False)  # fr, en, sw, etc.
    
    # Métadonnées
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return (
            f"<PreferencesNotificationAvancees("
            f"tenant={self.tenant_id}, "
            f"utilisateur={self.utilisateur_id}, "
            f"canaux={self.canaux_preferes}"
            f")>"
        )


class TemplateNotificationMultilingue(Base):
    """
    Templates de notification multilingues et personnalisables.
    """
    __tablename__ = "templates_notification_multilingues"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Identification du template
    nom_template = Column(String(100), nullable=False, index=True)
    type_notification = Column(String(50), nullable=False, index=True)
    
    # Contenu multilingue (JSON)
    contenu_multilingue = Column(JSON, nullable=False)
    # Exemple: {"fr": {"titre": "...", "message": "..."}, "en": {"titre": "...", "message": "..."}}
    
    # Variables dynamiques supportées (JSON array)
    variables_supportees = Column(JSON, nullable=False, default=[])
    # Exemple: ["nom_eleve", "nom_ecole", "date_incident", "note_obtenue"]
    
    # Personnalisation par école
    personnalisable_par_ecole = Column(Boolean, default=True, nullable=False)
    
    # Statut du template
    actif = Column(Boolean, default=True, nullable=False)
    version = Column(String(10), default="1.0", nullable=False)
    
    # Métadonnées
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(String(100), nullable=True)
    
    def __repr__(self):
        return (
            f"<TemplateNotificationMultilingue("
            f"nom={self.nom_template}, "
            f"type={self.type_notification}, "
            f"tenant={self.tenant_id}"
            f")>"
        )


class ConfigurationAntiSpam(Base):
    """
    Configuration anti-spam et limitation des notifications.
    """
    __tablename__ = "configuration_anti_spam"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Limites globales
    limite_notifications_par_utilisateur_jour = Column(Integer, default=50, nullable=False)
    limite_notifications_par_utilisateur_heure = Column(Integer, default=10, nullable=False)
    
    # Limites par type de notification (JSON)
    limites_par_type = Column(JSON, nullable=False, default={})
    # Exemple: {"ABSENCE": {"jour": 5, "heure": 2}, "BULLETIN": {"jour": 3, "heure": 1}}
    
    # Fusion de notifications similaires
    fusion_notifications_similaires = Column(Boolean, default=True, nullable=False)
    delai_fusion_minutes = Column(Integer, default=30, nullable=False)  # 30 minutes
    
    # Détection de spam
    detection_spam_active = Column(Boolean, default=True, nullable=False)
    seuil_spam_par_minute = Column(Integer, default=5, nullable=False)
    
    # Actions en cas de dépassement
    action_depassement_limite = Column(String(20), default="QUEUE", nullable=False)  # QUEUE, REJECT, ALERT
    
    # Métadonnées
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return (
            f"<ConfigurationAntiSpam("
            f"tenant={self.tenant_id}, "
            f"limite_jour={self.limite_notifications_par_utilisateur_jour}"
            f")>"
        )
