"""
Modèles SQLAlchemy pour les cours et les entités associées.
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    ForeignKey,
    DateTime,
    Enum,
    Float,
    Text,
    Time,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from ..db.database import Base


class JourSemaine(enum.Enum):
    """Jours de la semaine pour l'horaire."""

    LUNDI = "lundi"
    MARDI = "mardi"
    MERCREDI = "mercredi"
    JEUDI = "jeudi"
    VENDREDI = "vendredi"
    SAMEDI = "samedi"


class TypeCours(enum.Enum):
    """Types de cours."""

    SCIENTIFIQUE = "scientifique"
    LITTERAIRE = "litteraire"
    TECHNIQUE = "technique"
    ARTISTIQUE = "artistique"
    SPORTIF = "sportif"
    LANGUE = "langue"
    AUTRE = "autre"


class CoursCatalogue(Base):
    """Modèle pour le catalogue général des cours d'une école."""

    __tablename__ = "cours_catalogue"

    id = Column(Integer, primary_key=True, index=True)
    ecole_id = Column(Integer, ForeignKey("ecoles.id"), nullable=False)
    nom = Column(String(100), nullable=False)
    code = Column(String(20), nullable=False)
    type = Column(Enum(TypeCours), nullable=False)
    description = Column(Text, nullable=True)
    objectifs = Column(Text, nullable=True)
    manuel_reference = Column(String(255), nullable=True)

    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    supprime_le = Column(DateTime(timezone=True), nullable=True)
    est_supprime = Column(Boolean, default=False, nullable=False)

    ecole = relationship("Ecole", back_populates="cours_catalogues")
    instances_cours = relationship("CoursClasse", back_populates="cours_catalogue")

    def __repr__(self):
        return f"<CoursCatalogue {self.nom}>"


class CoursClasse(Base):
    """Instance d'un cours pour une classe et une année scolaire données."""

    __tablename__ = "cours_classe"

    id = Column(Integer, primary_key=True, index=True)
    cours_catalogue_id = Column(
        Integer, ForeignKey("cours_catalogue.id"), nullable=False
    )
    classe_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    annee_scolaire_id = Column(
        Integer, ForeignKey("annees_scolaires.id"), nullable=False
    )
    enseignant_link_id = Column(
        Integer, ForeignKey("user_school_links.id"), nullable=False
    )
    ponderation = Column(Integer, nullable=False, default=1)
    titre_bulletin = Column(String(150), nullable=True)
    sous_titre_bulletin = Column(String(150), nullable=True)

    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    supprime_le = Column(DateTime(timezone=True), nullable=True)
    est_supprime = Column(Boolean, default=False, nullable=False)

    cours_catalogue = relationship("CoursCatalogue", back_populates="instances_cours")
    classe = relationship("Classe", back_populates="cours")
    annee_scolaire = relationship("AnneeScolaire")
    enseignant_link = relationship("UserSchoolLink", back_populates="cours_enseignes")
    horaires = relationship("Horaire", back_populates="cours")
    evaluations = relationship("Evaluation", back_populates="cours")
    notes = relationship("Note", back_populates="cours_classe")
    resumes = relationship("ResumeNote", back_populates="cours_classe")

    def __repr__(self):
        return f"<CoursClasse id={self.id}>"


class Horaire(Base):
    """Modèle pour les horaires de cours."""

    __tablename__ = "horaires"

    id = Column(Integer, primary_key=True, index=True)
    cours_id = Column(Integer, ForeignKey("cours_classe.id"), nullable=False)
    jour = Column(Enum(JourSemaine), nullable=False)
    heure_debut = Column(Time, nullable=False)
    heure_fin = Column(Time, nullable=False)
    salle = Column(String(50), nullable=True)

    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    cours = relationship("CoursClasse", back_populates="horaires")

    def __repr__(self):
        return f"<Horaire {self.jour.value} {self.heure_debut}-{self.heure_fin}>"


class TypeEvaluation(enum.Enum):
    """Types d'évaluations."""

    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"
    TRAVAIL_PRATIQUE = "travail_pratique"
    PROJET = "projet"


class Evaluation(Base):
    """Modèle pour les évaluations."""

    __tablename__ = "evaluations"

    id = Column(Integer, primary_key=True, index=True)
    cours_id = Column(Integer, ForeignKey("cours_classe.id"), nullable=False)
    enseignant_link_id = Column(
        Integer, ForeignKey("user_school_links.id"), nullable=False
    )
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    type = Column(Enum(TypeEvaluation), nullable=False)
    titre = Column(String(100), nullable=False)
    date = Column(DateTime(timezone=True), nullable=False)
    total_points = Column(Integer, nullable=False, default=20)
    description = Column(Text, nullable=True)
    est_cloturee = Column(Boolean, default=False, nullable=False)

    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    cours = relationship("CoursClasse", back_populates="evaluations")
    enseignant_link = relationship(
        "UserSchoolLink", back_populates="evaluations_donnees"
    )
    resultats = relationship("ResultatEvaluation", back_populates="evaluation")

    def __repr__(self):
        return f"<Evaluation {self.titre}>"


class ResultatEvaluation(Base):
    """Modèle pour les résultats des évaluations."""

    __tablename__ = "resultats_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    evaluation_id = Column(Integer, ForeignKey("evaluations.id"), nullable=False)
    eleve_id = Column(Integer, ForeignKey("eleves.id"), nullable=False)
    points = Column(Float, nullable=False)
    commentaire = Column(Text, nullable=True)

    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    evaluation = relationship("Evaluation", back_populates="resultats")

    def __repr__(self):
        return (
            f"<ResultatEvaluation {self.evaluation_id}-{self.eleve_id}: {self.points}>"
        )
