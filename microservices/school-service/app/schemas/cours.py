"""
Schémas Pydantic pour la gestion des cours, catalogues, et évaluations.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime, time
from enum import Enum


# --- Enums ---
class JourSemaine(str, Enum):
    LUNDI = "lundi"
    MARDI = "mardi"
    MERCREDI = "mercredi"
    JEUDI = "jeudi"
    VENDREDI = "vendredi"
    SAMEDI = "samedi"


class TypeCours(str, Enum):
    SCIENTIFIQUE = "scientifique"
    LITTERAIRE = "litteraire"
    TECHNIQUE = "technique"
    ARTISTIQUE = "artistique"
    SPORTIF = "sportif"
    LANGUE = "langue"
    AUTRE = "autre"


# --- Catalogue de Cours ---
class CoursCatalogueBase(BaseModel):
    nom: str = Field(..., max_length=100)
    code: str = Field(..., max_length=20)
    type: TypeCours
    description: Optional[str] = None


class CoursCatalogueCreate(CoursCatalogueBase):
    pass


class CoursCatalogueUpdate(BaseModel):
    nom: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=20)
    type: Optional[TypeCours] = None
    description: Optional[str] = None


class CoursCatalogue(CoursCatalogueBase):
    id: int
    ecole_id: int

    class Config:
        orm_mode = True


# --- Cours par Classe ---
class CoursClasseBase(BaseModel):
    ponderation: int = Field(1, gt=0)
    objectifs: Optional[str] = None
    manuel_reference: Optional[str] = None
    sequence_affichage: Optional[int] = None


class CoursClasseCreate(CoursClasseBase):
    cours_catalogue_id: int
    enseignant_id: int
    annee_scolaire_id: int


class CoursClasseUpdate(BaseModel):
    ponderation: Optional[int] = Field(None, gt=0)
    enseignant_id: Optional[int] = None
    objectifs: Optional[str] = None
    manuel_reference: Optional[str] = None
    sequence_affichage: Optional[int] = None


class CoursClasse(CoursClasseBase):
    id: int
    classe_id: int
    cours_catalogue_id: int
    enseignant_id: int
    annee_scolaire_id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True


# --- Horaires ---
class HoraireBase(BaseModel):
    jour: JourSemaine
    heure_debut: time
    heure_fin: time
    salle: Optional[str] = Field(None, max_length=50)


class HoraireCreate(HoraireBase):
    cours_classe_id: int


class HoraireUpdate(HoraireBase):
    pass


class Horaire(HoraireBase):
    id: int
    cours_classe_id: int

    class Config:
        orm_mode = True


# --- Évaluations ---
class TypeEvaluation(str, Enum):
    INTERROGATION = "interrogation"
    DEVOIR = "devoir"
    EXAMEN = "examen"
    TRAVAIL_PRATIQUE = "travail_pratique"
    PROJET = "projet"


class EvaluationBase(BaseModel):
    type: TypeEvaluation
    titre: str = Field(..., max_length=150)
    date: datetime
    total_points: int = Field(20, gt=0)
    description: Optional[str] = None
    est_cloturee: bool = False


class EvaluationCreate(EvaluationBase):
    cours_classe_id: int
    enseignant_id: int
    periode_id: int


class EvaluationUpdate(BaseModel):
    titre: Optional[str] = Field(None, max_length=150)
    date: Optional[datetime] = None
    total_points: Optional[int] = Field(None, gt=0)
    description: Optional[str] = None
    est_cloturee: Optional[bool] = None


class Evaluation(EvaluationBase):
    id: int
    cours_classe_id: int
    enseignant_id: int
    periode_id: int

    class Config:
        orm_mode = True


# --- Résultats d'Évaluation ---
class ResultatEvaluationBase(BaseModel):
    points: float
    commentaire: Optional[str] = None


class ResultatEvaluationCreate(ResultatEvaluationBase):
    evaluation_id: int
    eleve_id: int


class ResultatEvaluationUpdate(BaseModel):
    points: Optional[float] = None
    commentaire: Optional[str] = None


class ResultatEvaluation(ResultatEvaluationBase):
    id: int
    evaluation_id: int
    eleve_id: int

    class Config:
        orm_mode = True
