"""
Modèles SQLAlchemy pour les demandes d'approbation
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, JSON, ForeignKey, Text
from sqlalchemy.sql import func
from datetime import datetime

from app.db.database import Base

class DemandeApprobation(Base):
    """
    Modèle pour les demandes d'approbation d'opérations financières
    """
    __tablename__ = "demandes_approbation"
    
    id = Column(Integer, primary_key=True, index=True)
    demandeur_id = Column(Integer, nullable=False)
    approbateur_role = Column(String(50), nullable=False)  # Rôle requis pour approuver
    approbateur_id = Column(Integer, nullable=True)  # ID de l'utilisateur qui a approuvé/rejeté
    
    type_operation = Column(String(100), nullable=False)
    entite_type = Column(String(50), nullable=False)
    entite_id = Column(Integer, nullable=True)
    
    details = Column(JSON, nullable=False)  # Détails de l'opération en JSON
    
    date_demande = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_traitement = Column(DateTime, nullable=True)  # Date d'approbation ou de rejet
    
    statut = Column(String(20), default="en_attente", nullable=False)  # en_attente, approuvee, rejetee
    raison_rejet = Column(Text, nullable=True)
    
    tenant_id = Column(String(50), nullable=False, index=True)
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    date_modification = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

class JournalApprobations(Base):
    """
    Journal des actions liées aux approbations
    """
    __tablename__ = "journal_approbations"
    
    id = Column(Integer, primary_key=True, index=True)
    demande_id = Column(Integer, ForeignKey("demandes_approbation.id"), nullable=False)
    utilisateur_id = Column(Integer, nullable=False)
    action = Column(String(50), nullable=False)  # creation, approbation, rejet, rappel, etc.
    details = Column(JSON, nullable=True)
    
    date_action = Column(DateTime, default=datetime.utcnow, nullable=False)
    tenant_id = Column(String(50), nullable=False, index=True)
