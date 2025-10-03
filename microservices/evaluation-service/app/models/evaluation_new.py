"""Modèles SQLAlchemy pour la gestion des évaluations, notes et bulletins.

Ce module définit les modèles de données suivants:
- Periode: Périodes d'évaluation (4 périodes + 2 semestres)
- Evaluation: Évaluations (interrogations, devoirs, examens)
- Note: Notes attribuées aux élèves lors des évaluations
- Bulletin: Bulletins de notes générés pour chaque élève
- ResultatCours: Résultats par cours dans un bulletin
- ValidationNote: Processus de validation des notes
"""
from datetime import datetime, date
from enum import Enum
from typing import List, Optional, TYPE_CHECKING

from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, Enum as SQLEnum,
    Float, ForeignKey, Integer, String, Text
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.validation import DemandeModificationNote
    from app.models.audit import AuditNote


class TypeEvaluation(str, Enum):
    """Types d'évaluations selon le système congolais."""
    
    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"
    TRAVAIL_PRATIQUE = "travail_pratique"
    PROJET = "projet"


class StatutPeriode(str, Enum):
    """Statuts possibles pour une période d'évaluation."""
    
    EN_COURS = "en_cours"
    REMISE_NOTES = "remise_notes"  # Période où les enseignants peuvent remettre les notes
    VERIFICATION = "verification"   # Période où les titulaires vérifient les notes
    VALIDATION = "validation"       # Période où le directeur des études valide les notes
    CLOTUREE = "cloturee"           # Période clôturée, seul le directeur des études peut modifier
    PUBLIEE = "publiee"             # Résultats publiés aux parents/élèves


class Periode(BaseModel):
    """Modèle pour les périodes d'évaluation (4 périodes + 2 semestres)."""

    __tablename__ = "periodes"

    ecole_id = Column(Integer, nullable=False, index=True)
    annee_scolaire_id = Column(Integer, nullable=False, index=True)
    nom = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)
    est_semestre = Column(Boolean, default=False, nullable=False)
    numero = Column(Integer, nullable=False)  # 1, 2, 3, 4 pour périodes, 1, 2 pour semestres
    statut = Column(SQLEnum(StatutPeriode), nullable=False, default=StatutPeriode.EN_COURS)
    date_cloture = Column(Date, nullable=True)
    cree_par = Column(Integer, nullable=False)
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    evaluations = relationship("Evaluation", back_populates="periode", cascade="all, delete-orphan")
    bulletins = relationship("Bulletin", back_populates="periode", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        return f"<Periode(id={self.id}, nom='{self.nom}', statut={self.statut})>"


class Evaluation(BaseModel):
    """Modèle pour les évaluations (interrogations, devoirs, examens)."""

    __tablename__ = "evaluations"

    cours_id = Column(Integer, nullable=False, index=True)
    enseignant_id = Column(Integer, nullable=False, index=True)
    classe_id = Column(Integer, nullable=False, index=True)
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    type = Column(SQLEnum(TypeEvaluation), nullable=False)
    titre = Column(String(100), nullable=False)
    date = Column(Date, nullable=False)
    max_points = Column(Float, nullable=False, default=20.0)
    ponderation = Column(Float, nullable=False, default=1.0)
    description = Column(Text, nullable=True)
    est_cloturee = Column(Boolean, default=False, nullable=False)
    cree_par = Column(Integer, nullable=False)
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    periode = relationship("Periode", back_populates="evaluations")
    notes = relationship("Note", back_populates="evaluation", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        return f"<Evaluation(id={self.id}, titre='{self.titre}', type={self.type})>"


class Note(BaseModel):
    """Modèle pour les notes d'évaluation."""

    __tablename__ = "notes"

    evaluation_id = Column(Integer, ForeignKey("evaluations.id"), nullable=False)
    eleve_id = Column(Integer, nullable=False, index=True)
    classe_id = Column(Integer, nullable=False, index=True)  # Redondant pour faciliter les requêtes
    valeur = Column(Float, nullable=False)
    commentaire = Column(Text, nullable=True)
    est_modifiee = Column(Boolean, default=False, nullable=False)
    modifie_par = Column(Integer, nullable=True)
    date_modification = Column(Date, nullable=True)
    raison_modification = Column(Text, nullable=True)
    cree_par = Column(Integer, nullable=False)
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    evaluation = relationship("Evaluation", back_populates="notes")
    audits = relationship("AuditNote", back_populates="note", cascade="all, delete-orphan")
    demandes_modification = relationship(
        "DemandeModificationNote", back_populates="note", cascade="all, delete-orphan"
    )

    # Contraintes
    __table_args__ = (
        CheckConstraint('valeur >= 0', name='check_valeur_positive'),
    )

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        return f"<Note(id={self.id}, eleve_id={self.eleve_id}, valeur={self.valeur})>"


class Bulletin(BaseModel):
    """Modèle pour les bulletins."""

    __tablename__ = "bulletins"

    eleve_id = Column(Integer, nullable=False, index=True)
    classe_id = Column(Integer, nullable=False, index=True)
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    annee_scolaire_id = Column(Integer, nullable=False, index=True)
    est_publie = Column(Boolean, default=False, nullable=False)
    date_publication = Column(Date, nullable=True)
    moyenne_generale = Column(Float, nullable=True)
    rang = Column(Integer, nullable=True)
    mention = Column(String(50), nullable=True)
    commentaire_general = Column(Text, nullable=True)
    commentaire_titulaire = Column(Text, nullable=True)
    commentaire_direction = Column(Text, nullable=True)
    bulletin_url = Column(String(255), nullable=True)
    cree_par = Column(Integer, nullable=False)
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    periode = relationship("Periode", back_populates="bulletins")
    resultats_cours = relationship(
        "ResultatCours", back_populates="bulletin", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        return f"<Bulletin(id={self.id}, eleve_id={self.eleve_id}, moyenne={self.moyenne_generale})>"


class ResultatCours(BaseModel):
    """Modèle pour les résultats par cours dans un bulletin."""

    __tablename__ = "resultats_cours"

    bulletin_id = Column(Integer, ForeignKey("bulletins.id"), nullable=False)
    cours_id = Column(Integer, nullable=False)
    moyenne = Column(Float, nullable=False)
    rang = Column(Integer, nullable=True)
    max_points = Column(Float, nullable=False, default=20.0)
    ponderation = Column(Float, nullable=False, default=1.0)
    commentaire = Column(Text, nullable=True)
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    bulletin = relationship("Bulletin", back_populates="resultats_cours")

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        return f"<ResultatCours(id={self.id}, cours_id={self.cours_id}, moyenne={self.moyenne})>"


class ValidationNote(BaseModel):
    """Modèle pour le processus de validation des notes (enseignant → titulaire → directeur)."""

    __tablename__ = "validations_notes"

    cours_id = Column(Integer, nullable=False, index=True)
    classe_id = Column(Integer, nullable=False, index=True)
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    enseignant_id = Column(Integer, nullable=False)
    date_soumission = Column(Date, nullable=True)
    
    # Étape du titulaire
    titulaire_id = Column(Integer, nullable=True)
    date_verification = Column(Date, nullable=True)
    verifie_titulaire = Column(Boolean, default=False, nullable=False)
    commentaire_titulaire = Column(Text, nullable=True)
    
    # Étape du directeur
    directeur_id = Column(Integer, nullable=True)
    date_validation = Column(Date, nullable=True)
    valide_directeur = Column(Boolean, default=False, nullable=False)
    commentaire_directeur = Column(Text, nullable=True)
    
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    periode = relationship("Periode")

    def __repr__(self) -> str:
        """Représentation en chaîne de l'instance."""
        statut = "validé" if self.valide_directeur else (
            "vérifié" if self.verifie_titulaire else "soumis"
        )
        return f"<ValidationNote(id={self.id}, cours={self.cours_id}, statut={statut})>"
