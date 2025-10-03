"""
Modèles pour le journal d'audit centralisé des notifications.
"""
from sqlalchemy import Column, Integer, String, DateTime, Text, JSON, Enum
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import enum

from .base import Base


class ActionAudit(enum.Enum):
    """Types d'actions auditées."""
    CREATION = "CREATION"
    LECTURE = "LECTURE"
    MODIFICATION = "MODIFICATION"
    SUPPRESSION = "SUPPRESSION"
    MARQUAGE_LUE = "MARQUAGE_LUE"
    TRAITEMENT = "TRAITEMENT"
    ARCHIVAGE = "ARCHIVAGE"
    ENVOI = "ENVOI"
    ECHEC_ENVOI = "ECHEC_ENVOI"
    TENTATIVE_ACCES_NON_AUTORISE = "TENTATIVE_ACCES_NON_AUTORISE"


class JournalAuditNotification(Base):
    """
    Journal d'audit pour toutes les actions sur les notifications.
    
    Permet un suivi complet et une traçabilité des opérations
    pour la conformité et la sécurité.
    """
    __tablename__ = "journal_audit_notifications"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Action auditée
    action = Column(Enum(ActionAudit), nullable=False, index=True)
    
    # Notification concernée
    notification_id = Column(Integer, nullable=True, index=True)
    type_notification = Column(String(50), nullable=True)
    
    # Utilisateur qui a effectué l'action
    utilisateur_id = Column(String(100), nullable=False, index=True)
    utilisateur_role = Column(String(50), nullable=True)
    
    # Détails de l'action
    description = Column(Text, nullable=True)
    donnees_avant = Column(JSON, nullable=True)  # État avant modification
    donnees_apres = Column(JSON, nullable=True)  # État après modification
    
    # Métadonnées techniques
    adresse_ip = Column(String(45), nullable=True)  # IPv4/IPv6
    user_agent = Column(Text, nullable=True)
    endpoint_api = Column(String(200), nullable=True)
    methode_http = Column(String(10), nullable=True)
    
    # Résultat de l'action
    succes = Column(String(10), nullable=False, default="OUI")  # OUI/NON
    code_erreur = Column(String(50), nullable=True)
    message_erreur = Column(Text, nullable=True)
    
    # Horodatage
    date_action = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    def __repr__(self):
        return (
            f"<JournalAuditNotification("
            f"id={self.id}, "
            f"tenant={self.tenant_id}, "
            f"action={self.action}, "
            f"utilisateur={self.utilisateur_id}, "
            f"date={self.date_action}"
            f")>"
        )


class ConfigurationAudit(Base):
    """
    Configuration du système d'audit par tenant.
    """
    __tablename__ = "configuration_audit"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, unique=True, index=True)
    
    # Paramètres d'audit
    audit_active = Column(String(10), default="OUI", nullable=False)  # OUI/NON
    retention_jours = Column(Integer, default=365, nullable=False)  # Rétention des logs
    
    # Types d'actions à auditer (JSON array)
    actions_auditees = Column(JSON, nullable=False, default=list)
    
    # Alertes de sécurité
    alerte_tentatives_non_autorisees = Column(String(10), default="OUI", nullable=False)
    seuil_tentatives_suspectes = Column(Integer, default=5, nullable=False)
    
    # Métadonnées
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return (
            f"<ConfigurationAudit("
            f"tenant={self.tenant_id}, "
            f"active={self.audit_active}, "
            f"retention={self.retention_jours}j"
            f")>"
        )
