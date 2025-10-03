"""
Modèles SQLAlchemy pour les élèves
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    ForeignKey,
    DateTime,
    Enum,
    Date,
    Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid
import enum

from ..db.database import Base


class Sexe(enum.Enum):
    """Sexe de l'élève"""

    MASCULIN = "M"
    FEMININ = "F"


class StatutEleve(enum.Enum):
    """Statut de l'élève dans l'école"""

    INSCRIT = "inscrit"
    TRANSFERE = "transfere"
    EXCLU = "exclu"
    ABANDONNE = "abandonne"
    DIPLOME = "diplome"


class Eleve(Base):
    """Modèle pour les élèves"""

    __tablename__ = "eleves"

    id = Column(Integer, primary_key=True, index=True)
    uuid = Column(
        String(36), unique=True, default=lambda: str(uuid.uuid4()), nullable=False
    )
    matricule = Column(String(20), unique=True, nullable=False)
    nom = Column(String(50), nullable=False)
    postnom = Column(String(50), nullable=False)
    prenom = Column(String(50), nullable=True)
    sexe = Column(Enum(Sexe), nullable=False)
    date_naissance = Column(Date, nullable=False)
    lieu_naissance = Column(String(100), nullable=True)
    adresse = Column(String(255), nullable=True)

    photo_url = Column(String(255), nullable=True)
    statut = Column(Enum(StatutEleve), default=StatutEleve.INSCRIT, nullable=False)
    date_inscription = Column(Date, nullable=False)

    # Informations sur les parents/tuteurs
    nom_parent = Column(String(100), nullable=True)
    telephone_parent = Column(String(20), nullable=True)
    email_parent = Column(String(100), nullable=True)
    profession_parent = Column(String(100), nullable=True)
    user_id_parent = Column(Integer, nullable=True)  # ID de l'utilisateur parent

    # Historique scolaire
    ecole_precedente = Column(String(100), nullable=True)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    archive_le = Column(DateTime(timezone=True), nullable=True)
    est_archive = Column(Boolean, default=False, nullable=False)

    # Relations
    inscriptions = relationship("ClasseEleve", back_populates="eleve")
    frais = relationship("FraisScolaire", back_populates="eleve")
    notes = relationship("Note", back_populates="eleve", cascade="all, delete-orphan")
    resumes = relationship(
        "ResumeNote", back_populates="eleve", cascade="all, delete-orphan"
    )
    classements = relationship(
        "ClassementClasse", back_populates="eleve", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Eleve {self.nom} {self.postnom}>"


class FraisScolaire(Base):
    """Modèle pour les frais scolaires des élèves"""

    __tablename__ = "frais_scolaires"

    id = Column(Integer, primary_key=True, index=True)
    eleve_id = Column(Integer, ForeignKey("eleves.id"), nullable=False)
    montant_total = Column(Integer, nullable=False)  # En francs congolais
    montant_paye = Column(Integer, default=0, nullable=False)
    est_solde = Column(Boolean, default=False, nullable=False)
    commentaire = Column(Text, nullable=True)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relations
    eleve = relationship("Eleve", back_populates="frais")
    paiements = relationship("Paiement", back_populates="frais_scolaire")

    def __repr__(self):
        return f"<FraisScolaire {self.eleve_id}>"


class Paiement(Base):
    """Modèle pour les paiements des frais scolaires"""

    __tablename__ = "paiements"

    id = Column(Integer, primary_key=True, index=True)
    frais_scolaire_id = Column(
        Integer, ForeignKey("frais_scolaires.id"), nullable=False
    )
    montant = Column(Integer, nullable=False)  # Montant en francs congolais
    date_paiement = Column(Date, nullable=False)
    mode_paiement = Column(
        String(50), nullable=False
    )  # Cash, Mobile Money, Banque, etc.
    reference = Column(String(100), nullable=True)  # Réf. de transaction
    commentaire = Column(Text, nullable=True)

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    comptable_id = Column(Integer, nullable=False)  # ID de l'utilisateur comptable

    # Relations
    frais_scolaire = relationship("FraisScolaire", back_populates="paiements")

    def __repr__(self):
        return f"<Paiement {self.montant}>"
