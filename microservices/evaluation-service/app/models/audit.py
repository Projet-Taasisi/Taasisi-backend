"""
Modèles pour l'audit et la traçabilité des opérations sensibles
"""
from sqlalchemy import Column, Integer, Float, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime

from ..db.database import Base


class AuditNote(Base):
    """
    Modèle pour enregistrer les modifications de notes à des fins d'audit
    """
    __tablename__ = "audit_notes"

    id = Column(Integer, primary_key=True, index=True)
    note_id = Column(Integer, ForeignKey("notes.id"), nullable=False)
    valeur_precedente = Column(Float, nullable=True)  # Peut être NULL lors de la création initiale
    valeur_nouvelle = Column(Float, nullable=False)
    motif = Column(Text, nullable=True)  # Justification de la modification
    modifie_par_id = Column(Integer, nullable=False)  # ID de l'utilisateur
    modifie_par_role = Column(String(50), nullable=False)  # Rôle de l'utilisateur
    modifie_le = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_address = Column(String(50), nullable=True)  # Pour des audits de sécurité
    
    # Relations
    note = relationship("Note", back_populates="audits")
    
    def __repr__(self):
        return f"<AuditNote(id={self.id}, note_id={self.note_id}, valeur_precedente={self.valeur_precedente}, valeur_nouvelle={self.valeur_nouvelle})>"
