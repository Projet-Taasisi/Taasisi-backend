import enum
from sqlalchemy import Column, Integer, Float, DateTime, ForeignKey, Enum, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class TypeEvaluation(enum.Enum):
    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"
    COMPETENCE = "competence"


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    valeur = Column(Float, nullable=False)
    ponderation = Column(Float, default=1.0, nullable=False)
    appreciation = Column(Text, nullable=True)

    type_evaluation = Column(Enum(TypeEvaluation), nullable=False)
    date_evaluation = Column(DateTime, nullable=False, default=func.now())

    # Corrected Foreign Keys
    eleve_id = Column(Integer, ForeignKey("eleves.id"), nullable=False)
    cours_classe_id = Column(Integer, ForeignKey("cours_classe.id"), nullable=False)
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    enseignant_link_id = Column(
        Integer, ForeignKey("user_school_links.id"), nullable=False
    )

    # Corrected Relationships
    eleve = relationship("Eleve", back_populates="notes")
    cours_classe = relationship("CoursClasse", back_populates="notes")
    periode = relationship("Periode", back_populates="notes")
    enseignant_link = relationship("UserSchoolLink", back_populates="notes_donnees")

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class ResumeNote(Base):
    __tablename__ = "resumes_notes"

    id = Column(Integer, primary_key=True, index=True)
    moyenne = Column(Float, nullable=False)
    moyenne_classe = Column(Float, nullable=True)
    rang_eleve = Column(Integer, nullable=True)
    appreciation_globale = Column(Text, nullable=True)

    # Corrected Foreign Keys
    eleve_id = Column(Integer, ForeignKey("eleves.id"), nullable=False)
    cours_classe_id = Column(Integer, ForeignKey("cours_classe.id"), nullable=False)
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)

    # Corrected Relationships
    eleve = relationship("Eleve", back_populates="resumes")
    cours_classe = relationship("CoursClasse", back_populates="resumes")
    periode = relationship("Periode", back_populates="resumes")

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class ClassementClasse(Base):
    __tablename__ = "classements_classes"

    id = Column(Integer, primary_key=True, index=True)
    moyenne_generale = Column(Float, nullable=False)
    rang = Column(Integer, nullable=False)
    total_points = Column(Float, nullable=False)
    decision_conseil = Column(Text, nullable=True)

    eleve_id = Column(Integer, ForeignKey("eleves.id"), nullable=False)
    classe_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)

    eleve = relationship("Eleve", back_populates="classements")
    classe = relationship("Classe", back_populates="classements")
    periode = relationship("Periode", back_populates="classements")

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
