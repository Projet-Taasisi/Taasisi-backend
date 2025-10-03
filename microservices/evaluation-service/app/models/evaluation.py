"""
Modèles SQLAlchemy pour la gestion des évaluations, notes et bulletins
"""
from sqlalchemy import (
    Column, Integer, String, Boolean, ForeignKey, DateTime, 
    Enum, Date, Text, Float, CheckConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
import enum

# Import pour les références circulaires
# Import pour les références circulaires sans utilisation directe
from typing import List, Optional
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models.validation import DemandeModificationNote
    from ..models.audit import AuditNote


from ..db.database import Base

class TypeEvaluation(enum.Enum):
    """Types d'évaluations selon le système congolais"""
    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"
    TRAVAIL_PRATIQUE = "travail_pratique"
    PROJET = "projet"



class StatutPeriode(enum.Enum):
    """Statuts possibles pour une période d'évaluation"""
    EN_COURS = "en_cours"
    REMISE_NOTES = "remise_notes"  # Période où les enseignants peuvent remettre les notes
    VERIFICATION = "verification"   # Période où les titulaires vérifient les notes
    VALIDATION = "validation"       # Période où le directeur des études valide les notes
    CLOTUREE = "cloturee"           # Période clôturée, seul le directeur des études peut modifier
    PUBLIEE = "publiee"             # Résultats publiés aux parents/élèves



class Periode(Base):
    """Modèle pour les périodes d'évaluation (4 périodes + 2 semestres)"""
    __tablename__ = "periodes"

    id = Column(Integer, primary_key=True, index=True)
    ecole_id = Column(Integer, nullable=False, index=True)  # Référence externe à l'école
    annee_scolaire_id = Column(Integer, nullable=False, index=True)  # Référence à l'année
    nom = Column(String(50), nullable=False)  # Ex: "1ère Période", "1er Semestre"
    numero = Column(Integer, nullable=False)  # 1-4 pour périodes, 5-6 pour semestres
    est_semestre = Column(Boolean, default=False, nullable=False)
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)
    statut = Column(Enum(StatutPeriode), default=StatutPeriode.EN_COURS, nullable=False)
    date_publication = Column(Date, nullable=True)  # Date de publication des résultats
    tenant_id = Column(String(50), nullable=False, index=True)  # ID du tenant

    # Champs pour l'audit
    cree_par = Column(Integer, nullable=False)  # ID de l'utilisateur créateur
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relations
    evaluations = relationship("Evaluation", back_populates="periode")
    bulletins = relationship("Bulletin", back_populates="periode")

    def __repr__(self):
        return f"<Periode {self.nom}>"



class Evaluation(Base):
    """Modèle pour les évaluations (interrogations, devoirs, examens)"""
    __tablename__ = "evaluations"

    id = Column(Integer, primary_key=True, index=True)
    cours_id = Column(Integer, nullable=False, index=True)  # Référence externe au cours
    enseignant_id = Column(Integer, nullable=False, index=True)  # Référence externe à l'enseignant
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    type = Column(Enum(TypeEvaluation), nullable=False)
    titre = Column(String(100), nullable=False)
    date = Column(Date, nullable=False)
    max_points = Column(Float, nullable=False, default=20.0)
    ponderation = Column(Float, nullable=False, default=1.0)  # Coefficient de l'évaluation
    description = Column(Text, nullable=True)
    est_cloturee = Column(Boolean, default=False, nullable=False)
    tenant_id = Column(String(50), nullable=False, index=True)  # ID du tenant pour multi-tenancy

    # Champs pour l'audit
    cree_par = Column(Integer, nullable=False)  # ID de l'utilisateur créateur
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relations
    periode = relationship("Periode", back_populates="evaluations")
    notes = relationship("Note", back_populates="evaluation")

    def __repr__(self):
        return f"<Evaluation {self.titre}>"



class Note(Base):
    """Modèle pour les notes d'évaluation"""
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    evaluation_id = Column(Integer, ForeignKey("evaluations.id"), nullable=False)
    eleve_id = Column(Integer, nullable=False, index=True)  # Référence externe à l'élève
    valeur = Column(Float, nullable=False)
    commentaire = Column(Text, nullable=True)
    est_modifiee = Column(Boolean, default=False, nullable=False)  # Si la note a été modifiée après clôture
    modifie_par = Column(Integer, nullable=True)  # ID de l'utilisateur qui a modifié la note
    raison_modification = Column(Text, nullable=True)  # Raison de la modification après clôture
    tenant_id = Column(String(50), nullable=False, index=True)  # ID du tenant pour multi-tenancy

    # Champs pour l'audit
    cree_par = Column(Integer, nullable=False)  # ID de l'utilisateur créateur
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relations
    evaluation = relationship("Evaluation", back_populates="notes")
    audits = relationship("AuditNote", back_populates="note", cascade="all, delete-orphan")
    demandes_modification = relationship("DemandeModificationNote", back_populates="note", cascade="all, delete-orphan")

    # Contrainte pour vérifier que la valeur est dans la plage valide
    __table_args__ = (
        CheckConstraint('valeur >= 0', name='check_valeur_positive'),
    )

    def __repr__(self):
        return f"<Note {self.evaluation_id}-{self.eleve_id}: {self.valeur}>"



class Bulletin(Base):
    """Modèle pour les bulletins"""
    __tablename__ = "bulletins"

    id = Column(Integer, primary_key=True, index=True)
    eleve_id = Column(Integer, nullable=False, index=True)  # Référence externe à l'élève
    classe_id = Column(Integer, nullable=False, index=True)  # Référence externe à la classe
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    est_publie = Column(Boolean, default=False, nullable=False)  # Si le bulletin est visible par les parents/élèves
    est_frais_scolaire_paye = Column(Boolean, default=False, nullable=False)  # Si l'élève est en ordre de paiement
    moyenne_generale = Column(Float, nullable=True)  # Moyenne générale de l'élève
    rang = Column(Integer, nullable=True)  # Classement de l'élève dans sa classe
    mention = Column(String(50), nullable=True)  # Mention (Excellent, Très Bien, Bien, etc.)
    commentaire_titulaire = Column(Text, nullable=True)  # Commentaire du titulaire
    commentaire_direction = Column(Text, nullable=True)  # Commentaire de la direction
    bulletin_url = Column(String(255), nullable=True)  # URL du bulletin PDF généré
    tenant_id = Column(String(50), nullable=False, index=True)  # ID du tenant pour multi-tenancy

    # Champs pour l'audit
    cree_par = Column(Integer, nullable=False)  # ID de l'utilisateur créateur
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relations
    periode = relationship("Periode", back_populates="bulletins")
    resultats_cours = relationship("ResultatCours", back_populates="bulletin")

    def __repr__(self):
        return f"<Bulletin {self.eleve_id}-{self.periode_id}>"



class ResultatCours(Base):
    """Modèle pour les résultats par cours dans un bulletin"""
    __tablename__ = "resultats_cours"

    id = Column(Integer, primary_key=True, index=True)
    bulletin_id = Column(Integer, ForeignKey("bulletins.id"), nullable=False)
    cours_id = Column(Integer, nullable=False)  # Référence externe au cours
    total_points = Column(Float, nullable=False)  # Total des points obtenus
    max_points = Column(Float, nullable=False)  # Maximum possible
    ponderation = Column(Float, nullable=False, default=1.0)  # Coefficient du cours
    pourcentage = Column(Float, nullable=False)  # Pourcentage obtenu
    commentaire = Column(Text, nullable=True)  # Commentaire de l'enseignant
    tenant_id = Column(String(50), nullable=False, index=True)  # ID du tenant pour multi-tenancy

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relations
    bulletin = relationship("Bulletin", back_populates="resultats_cours")

    def __repr__(self):
        return f"<ResultatCours {self.bulletin_id}-{self.cours_id}: {self.pourcentage}%>"



class ValidationNote(Base):
    """Modèle pour le processus de validation des notes (enseignant → titulaire → directeur)"""
    __tablename__ = "validations_notes"

    id = Column(Integer, primary_key=True, index=True)
    cours_id = Column(Integer, nullable=False, index=True)  # Référence externe au cours
    classe_id = Column(Integer, nullable=False, index=True)  # Référence externe à la classe
    periode_id = Column(Integer, ForeignKey("periodes.id"), nullable=False)
    enseignant_id = Column(Integer, nullable=False)  # ID de l'enseignant qui a soumis les notes
    date_soumission = Column(DateTime(timezone=True), nullable=True)  # Date de soumission par l'enseignant
    titulaire_id = Column(Integer, nullable=True)  # ID du titulaire qui a vérifié les notes
    date_verification = Column(DateTime(timezone=True), nullable=True)  # Date de vérification par le titulaire
    directeur_id = Column(Integer, nullable=True)  # ID du directeur des études qui a validé les notes
    date_validation = Column(DateTime(timezone=True), nullable=True)  # Date de validation par le directeur
    est_valide = Column(Boolean, default=False, nullable=False)  # Si les notes sont validées par le directeur
    commentaire = Column(Text, nullable=True)  # Commentaires du processus de validation
    tenant_id = Column(String(50), nullable=False, index=True)  # ID du tenant pour multi-tenancy

    # Champs pour l'audit
    cree_le = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relations
    periode = relationship("Periode")

    def __repr__(self):
        return f"<ValidationNote {self.cours_id}-{self.periode_id}>"
