"""
Modèles SQLAlchemy pour le service de discipline.

Ce module définit les modèles de données pour la gestion de la discipline scolaire,
des présences et des comportements des élèves, conformément au rôle du directeur
de discipline dans la hiérarchie scolaire en RDC.
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    ForeignKey,
    DateTime,
    Date,
    Time,
    Enum,
    Text,
    Float,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
import enum
from datetime import datetime

from app.db.database import Base


class TypeStatutPresence(str, enum.Enum):
    """Types de statut de présence pour un élève"""

    PRESENT = "present"
    ABSENT = "absent"
    RETARD = "retard"
    EXCUSE = "excuse"
    DISPENSE = "dispense"


class TypeSanction(str, enum.Enum):
    """Types de sanctions disciplinaires"""

    AVERTISSEMENT = "avertissement"
    BLAME = "blame"
    CONVOCATION_PARENTS = "convocation_parents"
    RETENUE = "retenue"
    TRAVAIL_SUPPLEMENTAIRE = "travail_supplementaire"
    EXCLUSION_TEMPORAIRE = "exclusion_temporaire"
    EXCLUSION_DEFINITIVE = "exclusion_definitive"
    AUTRE = "autre"


class TypeInfraction(str, enum.Enum):
    """Types d'infractions disciplinaires"""

    ABSENCE_NON_JUSTIFIEE = "absence_non_justifiee"
    RETARD = "retard"
    COMPORTEMENT_INADEQUAT = "comportement_inadequat"
    TRICHERIE = "tricherie"
    REFUS_OBEISSANCE = "refus_obeissance"
    VIOLENCE = "violence"
    DEGRADATION = "degradation"
    AUTRE = "autre"


class NiveauGravite(str, enum.Enum):
    """Niveaux de gravité des infractions"""

    FAIBLE = "faible"
    MOYEN = "moyen"
    ELEVE = "eleve"
    TRES_ELEVE = "tres_eleve"


class RegistrePresence(Base):
    """
    Modèle pour le registre de présence quotidien unique par classe.
    Créé UNE SEULE FOIS par l'enseignant de la première heure.
    """

    __tablename__ = "registres_presence"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False, index=True)
    classe_id = Column(Integer, nullable=False, index=True)
    annee_scolaire_id = Column(
        Integer, nullable=False, index=True
    )  # Ajout pour l'archivage

    # QUI a fait l'appel (enseignant de 1ère heure)
    enseignant_responsable_id = Column(
        Integer, nullable=False, index=True
    )  # Enseignant qui a créé le registre
    heure_appel = Column(DateTime, nullable=False, default=datetime.now)

    # STATUS du registre
    est_complet = Column(Boolean, default=True, nullable=False)
    est_verrouille = Column(
        Boolean, default=False, nullable=False
    )  # Empêche modifications directes
    commentaire_general = Column(Text, nullable=True)

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)
    createur_id = Column(Integer, nullable=False)
    modificateur_id = Column(Integer, nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    presences = relationship(
        "Presence", back_populates="registre", cascade="all, delete-orphan"
    )
    signalements = relationship(
        "SignalementPresence", back_populates="registre", cascade="all, delete-orphan"
    )

    # Contrainte: UN SEUL registre par classe et par jour
    __table_args__ = (
        UniqueConstraint(
            "date", "classe_id", "tenant_id", name="unique_registre_quotidien"
        ),
    )

    def __repr__(self):
        return f"<RegistrePresence(id={self.id}, date={self.date}, classe_id={self.classe_id}, responsable_id={self.enseignant_responsable_id})>"


class Presence(Base):
    """
    Modèle pour les présences individuelles des élèves
    """

    __tablename__ = "presences"

    id = Column(Integer, primary_key=True, index=True)
    registre_id = Column(Integer, ForeignKey("registres_presence.id"), nullable=False)
    eleve_id = Column(Integer, nullable=False, index=True)
    statut = Column(
        Enum(TypeStatutPresence), nullable=False, default=TypeStatutPresence.ABSENT
    )
    heure_arrivee = Column(Time, nullable=True)  # Pour les retards
    duree_retard = Column(Integer, nullable=True)  # En minutes
    justification = Column(Text, nullable=True)
    est_justifie = Column(Boolean, default=False)
    justifie_par_id = Column(Integer, nullable=True)  # ID de la personne qui a justifié
    date_justification = Column(DateTime, nullable=True)
    piece_jointe_url = Column(String(255), nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    registre = relationship("RegistrePresence", back_populates="presences")

    def __repr__(self):
        return (
            f"<Presence(id={self.id}, eleve_id={self.eleve_id}, statut={self.statut})>"
        )


class SignalementPresence(Base):
    """
    Modèle pour les signalements de changements de présence par les autres enseignants.
    Permet aux enseignants (autres que celui de 1ère heure) de signaler des changements
    observés pendant leurs cours.
    """

    __tablename__ = "signalements_presence"

    id = Column(Integer, primary_key=True, index=True)
    registre_id = Column(
        Integer, ForeignKey("registres_presence.id"), nullable=False, index=True
    )
    eleve_id = Column(Integer, nullable=False, index=True)

    # QUI signale
    enseignant_signalant_id = Column(Integer, nullable=False, index=True)
    heure_signalement = Column(DateTime, nullable=False, default=datetime.now)

    # CHANGEMENT observé
    ancien_statut = Column(Enum(TypeStatutPresence), nullable=False)
    nouveau_statut = Column(Enum(TypeStatutPresence), nullable=False)
    motif = Column(Text, nullable=False)  # Explication du changement

    # TRAITEMENT du signalement
    est_traite = Column(Boolean, default=False, nullable=False)
    traite_par_id = Column(Integer, nullable=True)  # Directeur/Secrétaire qui traite
    date_traitement = Column(DateTime, nullable=True)
    decision = Column(Text, nullable=True)  # Accepté/Refusé + raison

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    registre = relationship("RegistrePresence", back_populates="signalements")

    def __repr__(self):
        return (
            f"<SignalementPresence(id={self.id}, eleve_id={self.eleve_id}, "
            f"ancien={self.ancien_statut}, nouveau={self.nouveau_statut})>"
        )


class IncidentDisciplinaire(Base):
    """
    Modèle pour les incidents disciplinaires
    Créé par les enseignants ou le directeur de discipline
    """

    __tablename__ = "incidents_disciplinaires"

    id = Column(Integer, primary_key=True, index=True)
    eleve_id = Column(Integer, nullable=False, index=True)
    date_incident = Column(Date, nullable=False, index=True)
    heure_incident = Column(Time, nullable=True)
    lieu = Column(String(100), nullable=False)
    type_infraction = Column(Enum(TypeInfraction), nullable=False)
    niveau_gravite = Column(
        Enum(NiveauGravite), nullable=False, default=NiveauGravite.MOYEN
    )
    description = Column(Text, nullable=False)
    temoins = Column(String(255), nullable=True)
    cours_id = Column(
        Integer, nullable=True
    )  # Si l'incident a eu lieu pendant un cours
    enseignant_id = Column(Integer, nullable=True)  # Si signalé par un enseignant

    # Statut de traitement de l'incident
    est_traite = Column(Boolean, default=False)
    date_traitement = Column(DateTime, nullable=True)
    traite_par_id = Column(Integer, nullable=True)
    decision = Column(Text, nullable=True)

    # Parents informés ?
    parents_informes = Column(Boolean, default=False)
    date_information_parents = Column(DateTime, nullable=True)

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)
    createur_id = Column(Integer, nullable=False)
    modificateur_id = Column(Integer, nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    sanctions = relationship(
        "SanctionDisciplinaire", back_populates="incident", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<IncidentDisciplinaire(id={self.id}, eleve_id={self.eleve_id}, type={self.type_infraction})>"


class SanctionDisciplinaire(Base):
    """
    Modèle pour les sanctions disciplinaires
    Appliquées suite à un incident disciplinaire
    """

    __tablename__ = "sanctions_disciplinaires"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(
        Integer, ForeignKey("incidents_disciplinaires.id"), nullable=False
    )
    eleve_id = Column(Integer, nullable=False, index=True)
    type_sanction = Column(Enum(TypeSanction), nullable=False)
    description = Column(Text, nullable=False)
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=True)  # Pour les sanctions à durée déterminée

    # Attribution et suivi
    attribuee_par_id = Column(Integer, nullable=False)
    date_attribution = Column(DateTime, nullable=False, default=datetime.now)
    est_accomplie = Column(Boolean, default=False)
    date_accomplissement = Column(DateTime, nullable=True)

    # Signature des parents requise ?
    signature_parent_requise = Column(Boolean, default=False)
    est_signee = Column(Boolean, default=False)
    date_signature = Column(DateTime, nullable=True)
    parent_id = Column(Integer, nullable=True)
    commentaire_parent = Column(Text, nullable=True)

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)
    createur_id = Column(Integer, nullable=False)
    modificateur_id = Column(Integer, nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    # Relations
    incident = relationship("IncidentDisciplinaire", back_populates="sanctions")

    def __repr__(self):
        return f"<SanctionDisciplinaire(id={self.id}, eleve_id={self.eleve_id}, type={self.type_sanction})>"


class RegleDiscipline(Base):
    """
    Modèle pour les règles disciplinaires de l'école
    Configuré par la direction
    """

    __tablename__ = "regles_discipline"

    id = Column(Integer, primary_key=True, index=True)
    titre = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    type_infraction = Column(Enum(TypeInfraction), nullable=False)
    niveau_gravite = Column(Enum(NiveauGravite), nullable=False)
    sanctions_recommandees = Column(
        String(255), nullable=False
    )  # Liste de TypeSanction séparés par des virgules
    est_active = Column(Boolean, default=True)

    # Applicable à certains niveaux/classes ?
    niveaux_applicables = Column(
        String(255), nullable=True
    )  # Liste d'IDs de niveaux séparés par des virgules

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)
    createur_id = Column(Integer, nullable=False)
    modificateur_id = Column(Integer, nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    def __repr__(self):
        return f"<RegleDiscipline(id={self.id}, titre={self.titre}, niveau_gravite={self.niveau_gravite})>"


class RapportDisciplinaire(Base):
    """
    Modèle pour les rapports disciplinaires périodiques
    Générés automatiquement ou par le directeur de discipline
    """

    __tablename__ = "rapports_disciplinaires"

    id = Column(Integer, primary_key=True, index=True)
    eleve_id = Column(Integer, nullable=False, index=True)
    classe_id = Column(Integer, nullable=False, index=True)
    periode = Column(String(50), nullable=False)  # Semestre, trimestre, année
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)

    # Statistiques globales
    nb_absences = Column(Integer, default=0)
    nb_absences_justifiees = Column(Integer, default=0)
    nb_retards = Column(Integer, default=0)
    nb_retards_justifies = Column(Integer, default=0)
    nb_incidents = Column(Integer, default=0)
    nb_sanctions = Column(Integer, default=0)

    # Appréciation
    appreciation = Column(Text, nullable=True)
    note_conduite = Column(Float, nullable=True)  # Note sur 20 pour la conduite

    # Génération et validation
    est_genere = Column(Boolean, default=False)
    date_generation = Column(DateTime, nullable=True)
    est_valide = Column(Boolean, default=False)
    valide_par_id = Column(Integer, nullable=True)
    date_validation = Column(DateTime, nullable=True)

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)
    createur_id = Column(Integer, nullable=False)
    modificateur_id = Column(Integer, nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    def __repr__(self):
        return f"<RapportDisciplinaire(id={self.id}, eleve_id={self.eleve_id}, periode={self.periode})>"


class ParametrageDiscipline(Base):
    """
    Modèle pour les paramètres de discipline de l'école
    Configuré par la direction
    """

    __tablename__ = "parametrage_discipline"

    id = Column(Integer, primary_key=True, index=True)
    seuil_retard_minutes = Column(
        Integer, default=15
    )  # Minutes de retard avant d'être considéré comme absent
    limite_retards_periode = Column(
        Integer, default=3
    )  # Nombre de retards avant sanction automatique
    limite_absences_periode = Column(
        Integer, default=3
    )  # Nombre d'absences avant sanction automatique
    notifications_parents_activees = Column(
        Boolean, default=True
    )  # Envoyer des notifications aux parents
    delai_justification_jours = Column(
        Integer, default=3
    )  # Délai en jours pour justifier une absence

    # Configuration de la note de conduite
    calcul_note_conduite_auto = Column(
        Boolean, default=True
    )  # Calculer automatiquement la note de conduite
    impact_absence_points = Column(
        Float, default=0.5
    )  # Points retirés par absence non justifiée
    impact_retard_points = Column(
        Float, default=0.25
    )  # Points retirés par retard non justifié
    impact_incident_points = Column(
        Float, default=1.0
    )  # Points retirés par incident selon la gravité
    note_conduite_max = Column(Float, default=20.0)  # Note maximale de conduite

    # Suivi des modifications
    date_creation = Column(DateTime, nullable=False, default=datetime.now)
    date_modification = Column(DateTime, nullable=True, onupdate=datetime.now)
    createur_id = Column(Integer, nullable=False)
    modificateur_id = Column(Integer, nullable=True)

    # Données multi-tenant
    tenant_id = Column(String(50), nullable=False, index=True)

    def __repr__(self):
        return f"<ParametrageDiscipline(id={self.id}, tenant_id={self.tenant_id})>"
