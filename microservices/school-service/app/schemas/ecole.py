"""
Schémas Pydantic pour les écoles
"""

from pydantic import BaseModel, EmailStr, validator
from typing import Optional, List
from enum import Enum
from datetime import datetime, date

from .user_school_link import UserSchoolLink
from .classe_eleve import ClasseEleveRead


class TypeEcole(str, Enum):
    """Types d'écoles secondaires"""

    GENERALE = "generale"
    TECHNIQUE = "technique"
    PROFESSIONNELLE = "professionnelle"
    MIXTE = "mixte"


class EcoleBase(BaseModel):
    """Schéma de base pour les écoles"""

    nom: str
    code: str
    type: TypeEcole = TypeEcole.GENERALE
    adresse: Optional[str] = None
    ville: str
    province: str
    telephone: Optional[str] = None
    email: Optional[EmailStr] = None


class EcoleCreate(EcoleBase):
    """Schéma pour la création d'une école"""

    pass


class EcoleUpdate(BaseModel):
    """Schéma pour la mise à jour d'une école"""

    nom: Optional[str] = None
    type: Optional[TypeEcole] = None
    adresse: Optional[str] = None
    ville: Optional[str] = None
    province: Optional[str] = None
    telephone: Optional[str] = None
    email: Optional[EmailStr] = None
    est_active: Optional[bool] = None


class Ecole(EcoleBase):
    """Schéma pour la réponse école"""

    id: int
    uuid: str
    est_active: bool
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True


class EcolePaginated(BaseModel):
    """Schéma pour la réponse école paginée"""

    items: List[Ecole]
    total: int
    page: int
    size: int


class AnneeScolaireBase(BaseModel):
    """Schéma de base pour les années scolaires"""

    annee: str  # Format: 2023-2024
    date_debut: date
    date_fin: date
    est_active: bool = True


class AnneeScolaireCreate(AnneeScolaireBase):
    """Schéma pour la création d'une année scolaire"""

    ecole_id: int


class AnneeScolaireUpdate(BaseModel):
    """Schéma pour la mise à jour d'une année scolaire"""

    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    est_active: Optional[bool] = None


class AnneeScolaire(AnneeScolaireBase):
    """Schéma pour la réponse année scolaire"""

    id: int
    ecole_id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True


class PeriodeBase(BaseModel):
    """Schéma de base pour les périodes d'évaluation"""

    nom: str  # Ex: "1ère Période", "2ème Période", etc.
    numero: int  # 1, 2, 3, 4
    est_semestre: bool = False
    date_debut: date
    date_fin: date
    est_cloturee: bool = False


class PeriodeCreate(PeriodeBase):
    """Schéma pour la création d'une période"""

    annee_scolaire_id: int


class PeriodeUpdate(BaseModel):
    """Schéma pour la mise à jour d'une période"""

    nom: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    est_cloturee: Optional[bool] = None


class Periode(PeriodeBase):
    """Schéma pour la réponse période"""

    id: int
    annee_scolaire_id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True


class NiveauScolaire(str, Enum):
    """Niveaux scolaires dans le système congolais"""

    SEPTIEME = "7ème"
    HUITIEME = "8ème"
    PREMIERE = "1ère"
    DEUXIEME = "2ème"
    TROISIEME = "3ème"
    QUATRIEME = "4ème"


class SectionEcoleBase(BaseModel):
    """Schéma de base pour les sections par école"""

    code: str
    nom: str
    description: Optional[str] = None
    est_active: bool = True

    @validator("code")
    def code_must_be_uppercase_alphanumeric(cls, v):
        if not v.isalnum() or not v.isupper():
            raise ValueError(
                "Le code doit être en majuscules et ne contenir que des caractères alphanumériques"
            )
        return v

    @validator("nom")
    def nom_must_not_be_empty(cls, v):
        if not v.strip():
            raise ValueError("Le nom ne peut pas être vide")
        return v


class SectionEcoleCreate(SectionEcoleBase):
    """Schéma pour la création d'une section"""

    ecole_id: int


class SectionEcoleUpdate(BaseModel):
    """Schéma pour la mise à jour d'une section"""

    code: Optional[str] = None
    nom: Optional[str] = None
    description: Optional[str] = None
    est_active: Optional[bool] = None


class SectionEcole(SectionEcoleBase):
    """Schéma pour la réponse section"""

    id: int
    ecole_id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True


class ClasseBase(BaseModel):
    """Schéma de base pour les classes"""

    nom: str
    niveau: NiveauScolaire
    section_id: Optional[int] = None
    lettre: Optional[str] = None
    enseignant_titulaire_link_id: Optional[int] = None
    capacite: int = 40
    est_finaliste: bool = False

    @validator("nom")
    def nom_must_not_be_empty(cls, v):
        if not v.strip():
            raise ValueError("Le nom de la classe ne peut pas être vide")
        return v

    @validator("lettre")
    def lettre_must_be_single_character(cls, v):
        if v and len(v) > 1:
            raise ValueError("La lettre doit être un seul caractère")
        return v

    @validator("capacite")
    def capacite_must_be_positive(cls, v):
        if v <= 0:
            raise ValueError("La capacité doit être un nombre positif")
        if v > 100:
            raise ValueError("La capacité ne peut pas dépasser 100 élèves")
        return v

    @validator("section_id", "niveau")
    def validate_section_requirement(cls, v, values, **kwargs):
        field = kwargs.get("field")
        if field.name == "niveau" and v in [
            NiveauScolaire.PREMIERE,
            NiveauScolaire.DEUXIEME,
            NiveauScolaire.TROISIEME,
        ]:
            if "section_id" in values and values["section_id"] is None:
                raise ValueError(
                    "Une section est requise pour les classes de 1ère à 3ème année"
                )
        return v


class ClasseCreate(ClasseBase):
    """Schéma pour la création d'une classe"""

    ecole_id: int
    annee_scolaire_id: int


class ClasseUpdate(BaseModel):
    """Schéma pour la mise à jour d'une classe"""

    nom: Optional[str] = None
    enseignant_titulaire_link_id: Optional[int] = None
    capacite: Optional[int] = None
    est_finaliste: Optional[bool] = None


class Classe(ClasseBase):
    """Schéma pour la réponse classe"""

    id: int
    ecole_id: int
    annee_scolaire_id: int
    cree_le: datetime
    modifie_le: datetime
    enseignant_titulaire: Optional[UserSchoolLink] = None

    class Config:
        orm_mode = True


class ClasseDetail(Classe):
    """Schéma détaillé pour la classe avec les inscriptions"""

    inscriptions: List[ClasseEleveRead] = []

    class Config:
        orm_mode = True


class ClasseBulkCreate(BaseModel):
    """Schéma pour la création en masse de classes"""

    classes: List[ClasseCreate]

    class Config:
        schema_extra = {
            "example": {
                "classes": [
                    {
                        "nom": "7ème A",
                        "niveau": "7ème",
                        "lettre": "A",
                        "capacite": 40,
                        "est_finaliste": False,
                        "ecole_id": 1,
                        "annee_scolaire_id": 1,
                    },
                    {
                        "nom": "8ème B",
                        "niveau": "8ème",
                        "lettre": "B",
                        "capacite": 40,
                        "est_finaliste": False,
                        "ecole_id": 1,
                        "annee_scolaire_id": 1,
                    },
                ]
            }
        }


class ClasseBulkCreateResponse(BaseModel):
    """Schéma pour la réponse de création en masse de classes"""

    classes_created: int
    classes: List[Classe]


class EleveClasseAdd(BaseModel):
    """Schéma pour ajouter un élève à une classe"""

    eleve_id: int

    class Config:
        schema_extra = {"example": {"eleve_id": 123}}


class EleveClasseBulkAdd(BaseModel):
    """Schéma pour ajouter plusieurs élèves à une classe"""

    eleve_ids: List[int]

    class Config:
        schema_extra = {"example": {"eleve_ids": [123, 124, 125]}}


class EleveClasseResponse(BaseModel):
    """Schéma pour la réponse d'ajout d'élèves à une classe"""

    success: bool
    message: str
    eleves_ajoutes: int = 0
    eleves_ignores: int = 0


class EleveClasseTransfert(BaseModel):
    """Schéma pour le transfert d'un élève vers une autre classe"""

    eleve_id: int
    classe_destination_id: int

    class Config:
        schema_extra = {"example": {"eleve_id": 123, "classe_destination_id": 456}}


class EleveClasseTransfertBulk(BaseModel):
    """Schéma pour le transfert de plusieurs élèves vers une autre classe"""

    eleve_ids: List[int]
    classe_destination_id: int

    class Config:
        schema_extra = {
            "example": {"eleve_ids": [123, 124, 125], "classe_destination_id": 456}
        }


class EleveClasseTransfertResponse(BaseModel):
    """Schéma pour la réponse de transfert d'élèves entre classes"""

    success: bool
    message: str
    eleves_transferes: int = 0
    eleves_ignores: int = 0
    classe_origine: str
    classe_destination: str
