"""
Modèles pour le système de validation à double facteur des modifications critiques
"""
from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum
from datetime import datetime

from ..db.database import Base


class StatutDemandeModification(str, enum.Enum):
    """Statuts possibles pour une demande de modification après clôture"""
    EN_ATTENTE = "en_attente"            # Demande créée, en attente de validation
    APPROUVEE = "approuvee"              # Demande approuvée par le préfet
    REJETEE = "rejetee"                  # Demande rejetée par le préfet
    ANNULEE = "annulee"                  # Demande annulée par le directeur des études
    APPLIQUEE = "appliquee"              # Modification appliquée après approbation


class DemandeModificationNote(Base):
    """
    Modèle pour les demandes de modification de note après clôture
    Système de validation à double facteur: directeur des études -> préfet
    """
    __tablename__ = "demandes_modification_notes"
    
    id = Column(Integer, primary_key=True, index=True)
    note_id = Column(Integer, ForeignKey("notes.id", ondelete="CASCADE"), nullable=False)
    valeur_actuelle = Column(Float, nullable=False)
    valeur_proposee = Column(Float, nullable=False)
    justification = Column(String(500), nullable=False)
    
    # Statut de la demande
    statut = Column(Enum(StatutDemandeModification), default=StatutDemandeModification.EN_ATTENTE, nullable=False)
    
    # Informations sur le directeur des études qui a créé la demande
    initiateur_id = Column(Integer, nullable=False)
    initiateur_nom = Column(String(100), nullable=False)
    date_creation = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Informations sur le préfet qui a traité la demande
    validateur_id = Column(Integer, nullable=True)
    validateur_nom = Column(String(100), nullable=True)
    date_validation = Column(DateTime, nullable=True)
    commentaire_validateur = Column(String(500), nullable=True)
    
    # Informations sur l'application de la modification
    date_application = Column(DateTime, nullable=True)
    
    # Relations
    note = relationship("Note", back_populates="demandes_modification")
