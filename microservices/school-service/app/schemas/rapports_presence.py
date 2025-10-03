"""
Schémas Pydantic pour les rapports consolidés de présence et justifications groupées.
"""

from datetime import datetime
from datetime import date as date_type
from typing import List, Optional

from pydantic import BaseModel, Field

# Import des schémas de base
from .discipline import RegistrePresence


# ==============================================================================
# Schémas pour Rapports Consolidés - Directeur des Études
# ==============================================================================


class PeriodeRapport(BaseModel):
    """Période pour un rapport de présence."""
    
    date_debut: date_type
    date_fin: date_type
    total_jours: int


class StatistiquesGlobalesClasse(BaseModel):
    """Statistiques globales pour une classe."""
    
    total_presences_enregistrees: int
    presents: int
    absents: int
    excuses: int
    taux_presence_global: float


class StatistiquesEleveRapport(BaseModel):
    """Statistiques détaillées d'un élève pour un rapport."""
    
    eleve: dict  # Sera remplacé par EleveDetail si disponible
    total_jours: int
    presents: int
    absents: int
    retards: int
    excuses: int
    taux_presence: float


class RapportPresenceClasse(BaseModel):
    """Rapport consolidé de présence pour une classe."""
    
    classe: dict  # Sera remplacé par ClasseDetail si disponible
    periode: PeriodeRapport
    statistiques_globales: StatistiquesGlobalesClasse
    statistiques_par_eleve: List[StatistiquesEleveRapport]
    registres: List[RegistrePresence]


class StatistiquesClasseRapport(BaseModel):
    """Statistiques d'une classe pour le rapport école."""
    
    classe: dict  # Sera remplacé par ClasseDetail si disponible
    total_registres: int
    total_presences: int
    presents: int
    absents: int
    taux_presence: float


class StatistiquesGlobalesEcole(BaseModel):
    """Statistiques globales pour toute l'école."""
    
    total_classes: int
    total_registres: int
    total_presences_enregistrees: int
    presents: int
    absents: int
    taux_presence_ecole: float


class RapportPresenceEcole(BaseModel):
    """Rapport consolidé de présence pour toute l'école."""
    
    ecole_id: int
    periode: PeriodeRapport
    statistiques_globales: StatistiquesGlobalesEcole
    statistiques_par_classe: List[StatistiquesClasseRapport]


# ==============================================================================
# Schémas pour Justification Groupée des Présences
# ==============================================================================


class JustificationGroupeeRequest(BaseModel):
    """Requête pour justifier plusieurs présences en masse."""
    
    presence_ids: List[int] = Field(
        ..., 
        description="Liste des IDs des présences à justifier",
        min_items=1
    )
    motif_justification: str = Field(
        ..., 
        description="Motif de la justification",
        max_length=500
    )
    changer_statut_excuse: bool = Field(
        False,
        description="Si True, change le statut vers EXCUSE après justification"
    )


class JustificationDetail(BaseModel):
    """Détail d'une justification appliquée."""
    
    presence_id: int
    eleve_nom: str
    ancien_statut: str
    nouveau_statut: str
    justifiee: bool


class JustificationGroupeeResponse(BaseModel):
    """Réponse après justification groupée."""
    
    total_demandees: int
    total_justifiees: int
    total_echecs: int
    justifications_appliquees: List[JustificationDetail]
    echecs: List[dict]
    motif_applique: str
    justifiee_par: str
    date_justification: datetime
