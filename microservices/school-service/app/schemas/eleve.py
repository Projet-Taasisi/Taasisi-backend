"""
Schémas Pydantic pour les élèves
"""

from pydantic import BaseModel, Field, EmailStr, validator
from typing import Optional, List, Any
from datetime import datetime, date
from enum import Enum
from .classe_eleve import ClasseEleveRead


class Sexe(str, Enum):
    """Sexe de l'élève"""

    MASCULIN = "M"
    FEMININ = "F"


class StatutEleve(str, Enum):
    """Statut de l'élève dans l'école"""

    INSCRIT = "inscrit"
    TRANSFERE = "transfere"
    EXCLU = "exclu"
    ABANDONNE = "abandonne"
    DIPLOME = "diplome"


class EleveBase(BaseModel):
    """Schéma de base pour les élèves"""

    matricule: str
    nom: str
    postnom: str
    prenom: Optional[str] = None
    sexe: Sexe
    date_naissance: date
    lieu_naissance: Optional[str] = None
    adresse: Optional[str] = None
    photo_url: Optional[str] = None

    # Informations sur les parents/tuteurs
    nom_parent: Optional[str] = None
    telephone_parent: Optional[str] = None
    email_parent: Optional[EmailStr] = None
    profession_parent: Optional[str] = None
    user_id_parent: Optional[int] = None

    # Historique scolaire
    ecole_precedente: Optional[str] = None


class EleveCreate(EleveBase):
    """Schéma pour la création d'un élève"""

    date_inscription: date = Field(default_factory=date.today)
    statut: StatutEleve = StatutEleve.INSCRIT


class EleveInscriptionCreate(BaseModel):
    """Schéma pour l'inscription d'un élève existant dans une classe."""

    classe_id: int
    date_inscription: date = Field(default_factory=date.today)


class EleveTransfert(BaseModel):
    """Schéma pour le transfert d'un élève"""

    nouvelle_classe_id: int
    date_transfert: date = Field(default_factory=date.today)


class EleveDepart(BaseModel):
    """Schéma pour gérer le départ d'un élève."""

    nouveau_statut: StatutEleve
    date_depart: date = Field(default_factory=date.today)

    @validator("nouveau_statut")
    def statut_must_be_final(cls, v):
        """Vérifie que le statut est un statut de départ valide."""
        final_statuses = {
            StatutEleve.TRANSFERE,
            StatutEleve.EXCLU,
            StatutEleve.ABANDONNE,
            StatutEleve.DIPLOME,
        }
        if v not in final_statuses:
            valid_statuses = ", ".join(s.value for s in final_statuses)
            raise ValueError(
                f"Le statut doit être l'un des suivants : {valid_statuses}"
            )
        return v


class EleveUpdate(BaseModel):
    """Schéma pour la mise à jour d'un élève"""

    nom: Optional[str] = None
    postnom: Optional[str] = None
    prenom: Optional[str] = None
    sexe: Optional[Sexe] = None
    date_naissance: Optional[date] = None
    lieu_naissance: Optional[str] = None
    adresse: Optional[str] = None
    photo_url: Optional[str] = None

    # Informations sur les parents/tuteurs
    nom_parent: Optional[str] = None
    telephone_parent: Optional[str] = None
    email_parent: Optional[EmailStr] = None
    profession_parent: Optional[str] = None
    user_id_parent: Optional[int] = None


class Eleve(EleveBase):
    """Schéma pour la réponse élève"""

    id: int
    uuid: str
    statut: StatutEleve
    cree_le: datetime
    modifie_le: datetime
    inscriptions: List[ClasseEleveRead] = []

    class Config:
        orm_mode = True


class EleveDetail(Eleve):
    """Schéma détaillé pour l'élève avec des informations supplémentaires"""

    ecole_id: int
    ecole_nom: str
    frais_scolaires: Optional[List[Any]] = []

    class Config:
        orm_mode = True


class FraisScolaireBase(BaseModel):
    """Schéma de base pour les frais scolaires"""

    montant_total: int
    montant_paye: int = 0
    est_solde: bool = False
    commentaire: Optional[str] = None


class FraisScolaireCreate(FraisScolaireBase):
    """Schéma pour la création de frais scolaires"""

    eleve_id: int


class FraisScolaireUpdate(BaseModel):
    """Schéma pour la mise à jour des frais scolaires"""

    montant_total: Optional[int] = None
    montant_paye: Optional[int] = None
    est_solde: Optional[bool] = None
    commentaire: Optional[str] = None


class FraisScolaire(FraisScolaireBase):
    """Schéma pour la réponse frais scolaires"""

    id: int
    eleve_id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True


class PaiementBase(BaseModel):
    """Schéma de base pour les paiements"""

    montant: int
    date_paiement: date = Field(default_factory=date.today)
    mode_paiement: str
    reference: Optional[str] = None
    commentaire: Optional[str] = None


class PaiementCreate(PaiementBase):
    """Schéma pour la création d'un paiement"""

    frais_scolaire_id: int
    comptable_id: int


class PaiementUpdate(BaseModel):
    """Schéma pour la mise à jour d'un paiement"""

    montant: Optional[int] = None
    date_paiement: Optional[date] = None
    mode_paiement: Optional[str] = None
    reference: Optional[str] = None
    commentaire: Optional[str] = None


class Paiement(PaiementBase):
    """Schéma pour la réponse paiement"""

    id: int
    frais_scolaire_id: int
    comptable_id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True
