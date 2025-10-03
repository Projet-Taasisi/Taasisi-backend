"""
Modèles pour le tableau de bord analytique des notifications.
"""
from sqlalchemy import Column, Integer, String, DateTime, Text, JSON, Float, Boolean
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import enum

from .base import Base


class MetriqueNotification(Base):
    """
    Métriques de performance des notifications.
    
    Stockage des statistiques de performance pour analyse
    et optimisation du système de notifications.
    """
    __tablename__ = "metriques_notifications"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Période de la métrique
    date_metrique = Column(DateTime, nullable=False, index=True)
    periode_type = Column(String(20), nullable=False, index=True)  # HEURE, JOUR, SEMAINE, MOIS
    
    # Type de notification
    type_notification = Column(String(50), nullable=True, index=True)
    canal_communication = Column(String(20), nullable=True, index=True)
    
    # Métriques d'envoi
    total_notifications_envoyees = Column(Integer, default=0, nullable=False)
    total_notifications_delivrees = Column(Integer, default=0, nullable=False)
    total_notifications_echec = Column(Integer, default=0, nullable=False)
    
    # Métriques d'engagement
    total_notifications_lues = Column(Integer, default=0, nullable=False)
    total_notifications_traitees = Column(Integer, default=0, nullable=False)
    total_clics = Column(Integer, default=0, nullable=False)
    
    # Temps de réponse
    temps_moyen_lecture_minutes = Column(Float, nullable=True)
    temps_moyen_traitement_minutes = Column(Float, nullable=True)
    temps_moyen_envoi_secondes = Column(Float, nullable=True)
    
    # Taux de performance
    taux_delivraison = Column(Float, nullable=True)  # %
    taux_ouverture = Column(Float, nullable=True)    # %
    taux_clic = Column(Float, nullable=True)         # %
    taux_traitement = Column(Float, nullable=True)   # %
    
    # Métadonnées
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return (
            f"<MetriqueNotification("
            f"tenant={self.tenant_id}, "
            f"date={self.date_metrique}, "
            f"type={self.type_notification}, "
            f"envoyees={self.total_notifications_envoyees}"
            f")>"
        )


class RapportPerformance(Base):
    """
    Rapports de performance consolidés.
    """
    __tablename__ = "rapports_performance"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Identification du rapport
    nom_rapport = Column(String(100), nullable=False)
    type_rapport = Column(String(50), nullable=False, index=True)  # QUOTIDIEN, HEBDOMADAIRE, MENSUEL
    
    # Période couverte
    date_debut = Column(DateTime, nullable=False, index=True)
    date_fin = Column(DateTime, nullable=False, index=True)
    
    # Données du rapport (JSON)
    donnees_rapport = Column(JSON, nullable=False)
    
    # Résumé exécutif
    resume_executif = Column(Text, nullable=True)
    recommandations = Column(Text, nullable=True)
    
    # Statut du rapport
    statut = Column(String(20), default="GENERE", nullable=False)  # GENERE, ENVOYE, ARCHIVE
    
    # Métadonnées
    date_generation = Column(DateTime, default=datetime.utcnow, nullable=False)
    generateur_id = Column(String(100), nullable=True)
    
    def __repr__(self):
        return (
            f"<RapportPerformance("
            f"nom={self.nom_rapport}, "
            f"tenant={self.tenant_id}, "
            f"periode={self.date_debut} - {self.date_fin}"
            f")>"
        )


class ConfigurationWebhook(Base):
    """
    Configuration des webhooks pour intégrations externes.
    """
    __tablename__ = "configuration_webhooks"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Configuration du webhook
    nom_webhook = Column(String(100), nullable=False)
    url_webhook = Column(String(500), nullable=False)
    methode_http = Column(String(10), default="POST", nullable=False)
    
    # Authentification
    authentification_type = Column(String(20), nullable=True)  # BEARER, BASIC, API_KEY, NONE
    token_authentification = Column(String(500), nullable=True)
    
    # Événements déclencheurs (JSON array)
    evenements_declenches = Column(JSON, nullable=False, default=[])
    # Exemple: ["NOTIFICATION_CREEE", "NOTIFICATION_LUE", "NOTIFICATION_ECHEC"]
    
    # Filtres (JSON)
    filtres = Column(JSON, nullable=True)
    # Exemple: {"type_notification": ["ABSENCE", "BULLETIN"], "priorite": ["HAUTE", "CRITIQUE"]}
    
    # Configuration de retry
    retry_actif = Column(Boolean, default=True, nullable=False)
    max_tentatives = Column(Integer, default=3, nullable=False)
    delai_retry_secondes = Column(Integer, default=60, nullable=False)
    
    # Statut
    actif = Column(Boolean, default=True, nullable=False)
    derniere_execution = Column(DateTime, nullable=True)
    derniere_erreur = Column(Text, nullable=True)
    
    # Métadonnées
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    createur_id = Column(String(100), nullable=True)
    
    def __repr__(self):
        return (
            f"<ConfigurationWebhook("
            f"nom={self.nom_webhook}, "
            f"tenant={self.tenant_id}, "
            f"actif={self.actif}"
            f")>"
        )
