"""
Schémas Pydantic consolidés pour la discipline et la présence.
"""

from datetime import datetime, time
from datetime import date as date_type
from typing import List, Optional

from pydantic import BaseModel, Field

# Correction des imports pour pointer vers les modèles de school-service
from app.models.discipline import (
    TypeStatutPresence,
    TypeSanction,
    TypeInfraction,
    NiveauGravite,
)

# ==============================================================================
# Schémas pour Presence
# ==============================================================================


class PresenceBase(BaseModel):
    eleve_id: int
    statut: TypeStatutPresence = Field(default=TypeStatutPresence.ABSENT)
    heure_arrivee: Optional[time] = None
    duree_retard: Optional[int] = None
    justification: Optional[str] = None
    est_justifie: bool = False


class PresenceCreate(PresenceBase):
    pass


class PresenceUpdate(BaseModel):
    statut: Optional[TypeStatutPresence] = None
    heure_arrivee: Optional[time] = None
    duree_retard: Optional[int] = None
    justification: Optional[str] = None
    est_justifie: Optional[bool] = None
    justifie_par_id: Optional[int] = None
    date_justification: Optional[datetime] = None


class Presence(PresenceBase):
    id: int
    registre_id: int
    justifie_par_id: Optional[int] = None
    date_justification: Optional[datetime] = None

    class Config:
        orm_mode = True


class PresenceStatistiquesEleve(BaseModel):
    """Schéma pour les statistiques de présence d'un élève."""

    eleve_id: int
    date_debut: date_type
    date_fin: date_type
    total_jours_enregistres: int
    jours_presents: int
    jours_absents: int
    absences_justifiees: int
    taux_presence: float = Field(
        ...,
        description="Taux de présence en pourcentage (ex: 95.5)",
        ge=0,
        le=100,
    )


class EleveStatistiquesResume(BaseModel):
    """Résumé des statistiques de présence pour un élève."""

    eleve_id: int
    nom_complet: str
    taux_presence: float


class PresenceStatistiquesClasse(BaseModel):
    """Schéma pour les statistiques de présence d'une classe."""

    classe_id: int
    date_debut: date_type
    date_fin: date_type
    nombre_eleves_inscrits: int
    total_jours_enregistres: int
    taux_presence_moyen: float = Field(
        ...,
        description=(
            "Taux de présence moyen pour la classe en pourcentage."
        ),
        ge=0,
        le=100,
    )
    eleves_avec_faible_presence: List[
        EleveStatistiquesResume
    ] = Field(
        [],
        description=(
            "Liste des élèves avec un taux de présence inférieur à un "
            "seuil défini."
        ),
    )

    class Config:
        orm_mode = True


# ==============================================================================
# Schémas pour RegistrePresence Quotidien (Approche Simplifiée)
# ==============================================================================


class RegistrePresenceQuotidienCreate(BaseModel):
    """Schéma pour créer un registre de présence quotidien unique."""

    date: date_type = Field(..., description="Date de l'appel")
    classe_id: int = Field(..., description="ID de la classe")
    annee_scolaire_id: int = Field(..., description="ID de l'année scolaire")
    commentaire_general: Optional[str] = Field(
        None, description="Commentaire général sur l'appel du jour"
    )
    presences: List[PresenceCreate] = Field(
        ..., description="Liste des présences de tous les élèves"
    )


class RegistrePresenceConsultation(BaseModel):
    """Schéma pour consulter un registre existant."""

    id: int
    date: date_type
    classe_id: int
    enseignant_responsable_id: int
    heure_appel: datetime
    est_complet: bool
    est_verrouille: bool
    commentaire_general: Optional[str]

    # Statistiques rapides
    total_eleves: int
    presents: int
    absents: int
    retards: int
    taux_presence: float

    class Config:
        orm_mode = True


class RegistrePresenceUpdate(BaseModel):
    """Schéma pour mettre à jour un registre de présence."""

    est_complet: Optional[bool] = None
    est_verrouille: Optional[bool] = None
    commentaire_general: Optional[str] = None


class RegistrePresenceMasseCreate(BaseModel):
    """Schéma pour créer un registre de présence en masse."""

    date: date_type = Field(..., description="Date de l'appel")
    classe_id: int = Field(..., description="ID de la classe")
    cours_id: int = Field(..., description="ID du cours")
    periode: str = Field(..., description="Période de l'appel")
    commentaire: Optional[str] = Field(
        None, description="Commentaire général"
    )
    retards: List[int] = Field(
        [], description="Liste des IDs des élèves en retard"
    )
    absents: List[int] = Field(
        [], description="Liste des IDs des élèves absents"
    )
    excuses: List[int] = Field(
        [], description="Liste des IDs des élèves excusés"
    )


class RegistrePresence(BaseModel):
    """Schéma complet pour un registre de présence."""

    id: int
    date: date_type
    classe_id: int
    annee_scolaire_id: int
    enseignant_responsable_id: int
    heure_appel: datetime
    est_complet: bool
    est_verrouille: bool
    commentaire_general: Optional[str]

    # Relations
    presences: List[Presence] = []
    signalements: List["SignalementPresence"] = []

    # Métadonnées
    createur_id: int
    date_creation: datetime
    date_modification: Optional[datetime] = None
    modificateur_id: Optional[int] = None
    tenant_id: str

    class Config:
        orm_mode = True


# ==============================================================================
# Schémas pour SignalementPresence
# ==============================================================================


class SignalementPresenceCreate(BaseModel):
    """Schéma pour créer un signalement de changement de présence."""

    eleve_id: int = Field(..., description="ID de l'élève concerné")
    ancien_statut: TypeStatutPresence = Field(
        ..., description="Statut actuel dans le registre"
    )
    nouveau_statut: TypeStatutPresence = Field(
        ..., description="Nouveau statut observé"
    )
    motif: str = Field(
        ...,
        min_length=10,
        description="Explication détaillée du changement observé"
    )


class SignalementPresenceUpdate(BaseModel):
    """Schéma pour traiter un signalement (par directeur/secrétaire)."""

    est_traite: bool = Field(..., description="Signalement traité ou non")
    decision: Optional[str] = Field(
        None, description="Décision prise (accepté/refusé + raison)"
    )


class SignalementPresence(BaseModel):
    """Schéma complet pour un signalement de présence."""

    id: int
    registre_id: int
    eleve_id: int
    enseignant_signalant_id: int
    heure_signalement: datetime

    # Changement observé
    ancien_statut: TypeStatutPresence
    nouveau_statut: TypeStatutPresence
    motif: str

    # Traitement
    est_traite: bool
    traite_par_id: Optional[int]
    date_traitement: Optional[datetime]
    decision: Optional[str]

    # Métadonnées
    date_creation: datetime
    date_modification: Optional[datetime]
    tenant_id: str

    class Config:
        orm_mode = True


# ==============================================================================
# Schémas pour IncidentDisciplinaire (fusionnés et améliorés)
# ==============================================================================


class IncidentDisciplinaireBase(BaseModel):
    """Schéma de base pour les incidents disciplinaires."""

    eleve_id: int
    date_incident: date_type
    heure_incident: Optional[time] = None
    lieu: str = Field(..., max_length=255)
    type_infraction: TypeInfraction
    niveau_gravite: NiveauGravite = NiveauGravite.MOYEN
    description: str
    temoins: Optional[str] = None
    cours_id: Optional[int] = None


class IncidentDisciplinaireCreate(IncidentDisciplinaireBase):
    """Schéma pour la création d'un incident disciplinaire."""

    pass


class IncidentDisciplinaireUpdate(BaseModel):
    """Schéma pour la mise à jour d'un incident disciplinaire."""

    lieu: Optional[str] = Field(None, max_length=255)
    type_infraction: Optional[TypeInfraction] = None
    niveau_gravite: Optional[NiveauGravite] = None
    description: Optional[str] = None
    temoins: Optional[str] = None
    est_traite: Optional[bool] = None
    decision: Optional[str] = None
    parents_informes: Optional[bool] = None


class IncidentDisciplinaire(IncidentDisciplinaireBase):
    """Schéma pour la réponse d'un incident disciplinaire."""

    id: int
    school_id: int
    enseignant_id: Optional[int] = None
    est_traite: bool
    date_traitement: Optional[datetime] = None
    traite_par_id: Optional[int] = None
    decision: Optional[str] = None
    parents_informes: bool
    date_information_parents: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by: int
    updated_by: Optional[int] = None

    class Config:
        orm_mode = True


# ==============================================================================
# Schémas pour SanctionDisciplinaire (fusionnés et améliorés)
# ==============================================================================


class SanctionDisciplinaireBase(BaseModel):
    """Schéma de base pour les sanctions disciplinaires."""

    eleve_id: int
    type_sanction: TypeSanction  # Utilisation de l'Enum directement
    description: str
    date_debut: date_type
    date_fin: Optional[date_type] = None
    signature_parent_requise: bool = False


class SanctionDisciplinaireCreate(SanctionDisciplinaireBase):
    """Schéma pour la création d'une sanction disciplinaire."""

    incident_id: int


class SanctionDisciplinaireUpdate(BaseModel):
    """Schéma pour la mise à jour d'une sanction disciplinaire."""

    type_sanction: Optional[TypeSanction] = None
    description: Optional[str] = None
    date_debut: Optional[date_type] = None
    date_fin: Optional[date_type] = None
    est_accomplie: Optional[bool] = None
    est_signee: Optional[bool] = None
    commentaire_parent: Optional[str] = None


class SanctionDisciplinaire(SanctionDisciplinaireBase):
    """Schéma pour la réponse d'une sanction disciplinaire."""

    id: int
    incident_id: int
    school_id: int
    attribuee_par_id: int
    date_attribution: datetime
    est_accomplie: bool
    date_accomplissement: Optional[datetime] = None
    est_signee: bool
    date_signature: Optional[datetime] = None
    parent_id: Optional[int] = None
    commentaire_parent: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by: int
    updated_by: Optional[int] = None

    class Config:
        orm_mode = True
