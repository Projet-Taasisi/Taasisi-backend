"""
Modèle d'association pour l'inscription d'un élève dans une classe.
"""

from sqlalchemy import Column, Integer, ForeignKey, DateTime, Date, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from ..db.database import Base


class ClasseEleve(Base):
    __tablename__ = "classe_eleve"

    id = Column(Integer, primary_key=True, index=True)
    classe_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    eleve_id = Column(Integer, ForeignKey("eleves.id"), nullable=False)
    date_inscription = Column(Date, nullable=False, default=func.now())
    date_depart = Column(Date, nullable=True)
    ecole_precedente = Column(
        String(255), nullable=True
    )  # École de provenance de l'élève

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relations
    classe = relationship("Classe", back_populates="inscriptions")
    eleve = relationship("Eleve", back_populates="inscriptions")

    def __repr__(self):
        return f"<ClasseEleve classe={self.classe_id} eleve={self.eleve_id}>"
