"""
Schémas Pydantic pour la gestion des évaluations, notes et bulletins
"""
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime, date
from enum import Enum

class TypeEvaluation(str, Enum):
    """Types d'évaluations selon le système congolais"""
    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"
    TRAVAIL_PRATIQUE = "travail_pratique"
    PROJET = "projet"

class StatutPeriode(str, Enum):
    """Statuts possibles pour une période d'évaluation"""
    EN_COURS = "en_cours"
    REMISE_NOTES = "remise_notes"  # Période où les enseignants peuvent remettre les notes
    VERIFICATION = "verification"   # Période où les titulaires vérifient les notes
    VALIDATION = "validation"       # Période où le directeur des études valide les notes
    CLOTUREE = "cloturee"           # Période clôturée, seul le directeur des études peut modifier
    PUBLIEE = "publiee"             # Résultats publiés aux parents/élèves

class PeriodeBase(BaseModel):
    """Schéma de base pour les périodes d'évaluation"""
    ecole_id: int
    annee_scolaire_id: int
    nom: str
    numero: int
    est_semestre: bool = False
    date_debut: date
    date_fin: date
    statut: StatutPeriode = StatutPeriode.EN_COURS
    date_publication: Optional[date] = None

class PeriodeCreate(PeriodeBase):
    """Schéma pour la création d'une période d'évaluation"""
    tenant_id: str
    cree_par: int

class PeriodeUpdate(BaseModel):
    """Schéma pour la mise à jour d'une période d'évaluation"""
    nom: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    statut: Optional[StatutPeriode] = None
    date_publication: Optional[date] = None

class Periode(PeriodeBase):
    """Schéma pour la réponse période d'évaluation"""
    id: int
    tenant_id: str
    cree_par: int
    cree_le: datetime
    modifie_le: datetime
    
    class Config:
        orm_mode = True

class EvaluationBase(BaseModel):
    """Schéma de base pour les évaluations"""
    cours_id: int
    enseignant_id: int
    periode_id: int
    type: TypeEvaluation
    titre: str
    date: date
    max_points: float = 20.0
    ponderation: float = 1.0
    description: Optional[str] = None
    est_cloturee: bool = False

class EvaluationCreate(EvaluationBase):
    """Schéma pour la création d'une évaluation"""
    tenant_id: str
    cree_par: int

class EvaluationUpdate(BaseModel):
    """Schéma pour la mise à jour d'une évaluation"""
    titre: Optional[str] = None
    date: Optional[date] = None
    max_points: Optional[float] = None
    ponderation: Optional[float] = None
    description: Optional[str] = None
    est_cloturee: Optional[bool] = None

class Evaluation(EvaluationBase):
    """Schéma pour la réponse évaluation"""
    id: int
    tenant_id: str
    cree_par: int
    cree_le: datetime
    modifie_le: datetime
    
    class Config:
        orm_mode = True

class EvaluationDetail(Evaluation):
    """Schéma détaillé pour une évaluation avec informations supplémentaires"""
    cours_nom: str
    enseignant_nom: str
    periode_nom: str
    nombre_notes: int
    moyenne_classe: Optional[float] = None
    
    class Config:
        orm_mode = True

class NoteBase(BaseModel):
    """Schéma de base pour les notes d'évaluation"""
    evaluation_id: int
    eleve_id: int
    valeur: float
    commentaire: Optional[str] = None
    
    @validator('valeur')
    def valeur_must_be_positive(cls, v):
        if v < 0:
            raise ValueError('La valeur de la note doit être positive')
        return v

class NoteCreate(NoteBase):
    """Schéma pour la création d'une note"""
    tenant_id: str
    cree_par: int

class NoteBatchCreate(BaseModel):
    """Schéma pour la création en lot de notes"""
    evaluation_id: int
    notes: List[Dict[str, Any]]  # Liste de notes avec eleve_id et valeur
    tenant_id: str
    cree_par: int

class NoteUpdate(BaseModel):
    """Schéma pour la mise à jour d'une note"""
    valeur: Optional[float] = None
    commentaire: Optional[str] = None
    est_modifiee: Optional[bool] = None
    modifie_par: Optional[int] = None
    raison_modification: Optional[str] = None

class Note(NoteBase):
    """Schéma pour la réponse note"""
    id: int
    tenant_id: str
    est_modifiee: bool
    modifie_par: Optional[int] = None
    raison_modification: Optional[str] = None
    cree_par: int
    cree_le: datetime
    modifie_le: datetime
    
    class Config:
        orm_mode = True

class NoteDetail(Note):
    """Schéma détaillé pour une note avec informations supplémentaires"""
    eleve_nom: str
    eleve_matricule: str
    evaluation_titre: str
    evaluation_max_points: float
    cours_nom: str
    
    class Config:
        orm_mode = True

class BulletinBase(BaseModel):
    """Schéma de base pour les bulletins"""
    eleve_id: int
    classe_id: int
    periode_id: int
    est_publie: bool = False
    est_frais_scolaire_paye: bool = False
    moyenne_generale: Optional[float] = None
    rang: Optional[int] = None
    mention: Optional[str] = None
    commentaire_titulaire: Optional[str] = None
    commentaire_direction: Optional[str] = None
    bulletin_url: Optional[str] = None

class BulletinCreate(BulletinBase):
    """Schéma pour la création d'un bulletin"""
    tenant_id: str
    cree_par: int

class BulletinUpdate(BaseModel):
    """Schéma pour la mise à jour d'un bulletin"""
    est_publie: Optional[bool] = None
    est_frais_scolaire_paye: Optional[bool] = None
    moyenne_generale: Optional[float] = None
    rang: Optional[int] = None
    mention: Optional[str] = None
    commentaire_titulaire: Optional[str] = None
    commentaire_direction: Optional[str] = None
    bulletin_url: Optional[str] = None

class Bulletin(BulletinBase):
    """Schéma pour la réponse bulletin"""
    id: int
    tenant_id: str
    cree_par: int
    cree_le: datetime
    modifie_le: datetime
    
    class Config:
        orm_mode = True

class ResultatCoursBase(BaseModel):
    """Schéma de base pour les résultats par cours"""
    bulletin_id: int
    cours_id: int
    total_points: float
    max_points: float
    ponderation: float = 1.0
    pourcentage: float
    commentaire: Optional[str] = None

class ResultatCoursCreate(ResultatCoursBase):
    """Schéma pour la création d'un résultat de cours"""
    tenant_id: str

class ResultatCours(ResultatCoursBase):
    """Schéma pour la réponse résultat de cours"""
    id: int
    tenant_id: str
    cree_le: datetime
    modifie_le: datetime
    
    class Config:
        orm_mode = True

class BulletinDetail(Bulletin):
    """Schéma détaillé pour un bulletin avec les résultats des cours"""
    eleve_nom: str
    eleve_matricule: str
    classe_nom: str
    periode_nom: str
    resultats_cours: List[Dict[str, Any]]
    
    class Config:
        orm_mode = True

class ValidationNoteBase(BaseModel):
    """Schéma de base pour la validation des notes"""
    cours_id: int
    classe_id: int
    periode_id: int
    enseignant_id: int
    date_soumission: Optional[datetime] = None
    titulaire_id: Optional[int] = None
    date_verification: Optional[datetime] = None
    directeur_id: Optional[int] = None
    date_validation: Optional[datetime] = None
    est_valide: bool = False
    commentaire: Optional[str] = None

class ValidationNoteCreate(ValidationNoteBase):
    """Schéma pour la création d'une validation de notes"""
    tenant_id: str

class ValidationNoteUpdate(BaseModel):
    """Schéma pour la mise à jour d'une validation de notes"""
    date_soumission: Optional[datetime] = None
    titulaire_id: Optional[int] = None
    date_verification: Optional[datetime] = None
    directeur_id: Optional[int] = None
    date_validation: Optional[datetime] = None
    est_valide: Optional[bool] = None
    commentaire: Optional[str] = None

class ValidationNote(ValidationNoteBase):
    """Schéma pour la réponse validation de notes"""
    id: int
    tenant_id: str
    cree_le: datetime
    modifie_le: datetime
    
    class Config:
        orm_mode = True

class StatistiquesCours(BaseModel):
    """Schéma pour les statistiques d'un cours"""
    cours_id: int
    cours_nom: str
    periode_id: int
    periode_nom: str
    nombre_eleves: int
    moyenne_classe: float
    meilleure_note: float
    moins_bonne_note: float
    taux_reussite: float  # Pourcentage d'élèves ayant obtenu au moins 50%
    distribution: Dict[str, int]  # Distribution des notes par tranche
    enseignant_nom: str
