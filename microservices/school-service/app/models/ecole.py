"""
Modèles SQLAlchemy pour les écoles et leur organisation
"""

import enum
import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base
from app.models.enums import RoleEnum


class TypeEcole(str, enum.Enum):
    """Types d'écoles secondaires"""

    GENERALE = "generale"
    TECHNIQUE = "technique"
    PROFESSIONNELLE = "professionnelle"
    MIXTE = "mixte"


class Ecole(Base):
    """Modèle pour les écoles secondaires"""

    __tablename__ = "ecoles"

    id = Column(Integer, primary_key=True, index=True)
    uuid = Column(
        String(36), unique=True, default=lambda: str(uuid.uuid4()), nullable=False
    )
    nom = Column(String(100), nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    type = Column(Enum(TypeEcole), nullable=False, default=TypeEcole.GENERALE)
    adresse = Column(String(255), nullable=True)
    ville = Column(String(100), nullable=False)
    province = Column(String(100), nullable=False)
    telephone = Column(String(20), nullable=True)
    email = Column(String(100), nullable=True)
    est_active = Column(Boolean, default=True, nullable=False)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    supprime_le = Column(DateTime(timezone=True), nullable=True)
    est_supprime = Column(Boolean, default=False, nullable=False)

    # Relations
    annees_scolaires = relationship("AnneeScolaire", back_populates="ecole")
    sections = relationship("SectionEcole", back_populates="ecole")
    classes = relationship("Classe", back_populates="ecole")
    user_links = relationship("UserSchoolLink", back_populates="ecole")
    cours_catalogues = relationship("CoursCatalogue", back_populates="ecole")

    def __repr__(self):
        return f"<Ecole {self.nom}>"


class AnneeScolaire(Base):
    """Modèle pour les années scolaires"""

    __tablename__ = "annees_scolaires"

    id = Column(Integer, primary_key=True, index=True)
    ecole_id = Column(Integer, ForeignKey("ecoles.id"), nullable=False)
    annee = Column(String(9), nullable=False)  # Format: 2023-2024
    date_debut = Column(DateTime(timezone=True), nullable=False)
    date_fin = Column(DateTime(timezone=True), nullable=False)
    est_active = Column(Boolean, default=True, nullable=False)
    est_archivee = Column(Boolean, default=False, nullable=False)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    ecole = relationship("Ecole", back_populates="annees_scolaires")
    periodes = relationship("Periode", back_populates="annee_scolaire")
    classes = relationship("Classe", back_populates="annee_scolaire")

    def __repr__(self):
        return f"<AnneeScolaire {self.annee}>"


class Periode(Base):
    """Modèle pour les périodes d'évaluation (4 périodes divisées en 2 semestres)"""

    __tablename__ = "periodes"

    id = Column(Integer, primary_key=True, index=True)
    annee_scolaire_id = Column(
        Integer, ForeignKey("annees_scolaires.id"), nullable=False
    )
    nom = Column(String(50), nullable=False)  # Ex: "1ère Période"
    numero = Column(Integer, nullable=False)  # 1, 2, 3, 4
    est_semestre = Column(
        Boolean, default=False, nullable=False
    )  # True pour les 1er et 2ème semestres
    date_debut = Column(DateTime(timezone=True), nullable=False)
    date_fin = Column(DateTime(timezone=True), nullable=False)
    est_cloturee = Column(Boolean, default=False, nullable=False)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    annee_scolaire = relationship("AnneeScolaire", back_populates="periodes")
    notes = relationship("Note", back_populates="periode")
    resumes = relationship("ResumeNote", back_populates="periode")
    classements = relationship("ClassementClasse", back_populates="periode")

    def __repr__(self):
        return f"<Periode {self.nom}>"


class UserSchoolLink(Base):
    """Modèle d'association entre un Utilisateur et une École, définissant le rôle."""

    __tablename__ = "user_school_links"

    id = Column(Integer, primary_key=True, index=True)
    user_uuid = Column(
        String(36), nullable=False, index=True
    )  # UUID de l'utilisateur (de auth-service)
    ecole_id = Column(Integer, ForeignKey("ecoles.id"), nullable=False)
    role = Column(
        Enum(RoleEnum), nullable=False
    )  # Rôle spécifique de l'utilisateur dans cette école
    est_actif = Column(Boolean, default=True, nullable=False)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    ecole = relationship("Ecole", back_populates="user_links")
    classes_titulaires = relationship("Classe", back_populates="enseignant_titulaire")
    cours_enseignes = relationship("CoursClasse", back_populates="enseignant_link")
    evaluations_donnees = relationship("Evaluation", back_populates="enseignant_link")
    notes_donnees = relationship("Note", back_populates="enseignant_link")

    def __repr__(self):
        return (
            f"<UserSchoolLink user={self.user_uuid} ecole={self.ecole_id} "
            f"role={self.role}>"
        )


class NiveauScolaire(str, enum.Enum):
    """Niveaux scolaires dans le système congolais"""

    SEPTIEME = "7ème"
    HUITIEME = "8ème"
    PREMIERE = "1ère"
    DEUXIEME = "2ème"
    TROISIEME = "3ème"
    QUATRIEME = "4ème"


class SectionEcole(Base):
    """Modèle pour les sections personnalisées par école"""

    __tablename__ = "sections_ecole"

    id = Column(Integer, primary_key=True, index=True)
    ecole_id = Column(Integer, ForeignKey("ecoles.id"), nullable=False)
    nom = Column(String(100), nullable=False)
    code = Column(String(20), nullable=False)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    ecole = relationship("Ecole", back_populates="sections")
    classes = relationship("Classe", back_populates="section")

    __table_args__ = (
        UniqueConstraint("ecole_id", "code", name="uix_section_ecole_code"),
    )


class Classe(Base):
    """Modèle pour les classes"""

    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True)
    ecole_id = Column(Integer, ForeignKey("ecoles.id"), nullable=False)
    annee_scolaire_id = Column(
        Integer, ForeignKey("annees_scolaires.id"), nullable=False
    )
    section_id = Column(Integer, ForeignKey("sections_ecole.id"), nullable=False)
    enseignant_titulaire_id = Column(
        Integer, ForeignKey("user_school_links.id"), nullable=True
    )
    nom = Column(String(100), nullable=False)
    niveau = Column(Enum(NiveauScolaire), nullable=False)
    capacite = Column(Integer, nullable=True)
    est_archivee = Column(Boolean, default=False, nullable=False)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    ecole = relationship("Ecole", back_populates="classes")
    annee_scolaire = relationship("AnneeScolaire", back_populates="classes")
    section = relationship("SectionEcole", back_populates="classes")
    enseignant_titulaire = relationship(
        "UserSchoolLink", back_populates="classes_titulaires"
    )
    inscriptions = relationship("ClasseEleve", back_populates="classe")
    cours = relationship("CoursClasse", back_populates="classe")
    classements = relationship("ClassementClasse", back_populates="classe")

    def __repr__(self):
        return f"<Classe {self.nom}>"
