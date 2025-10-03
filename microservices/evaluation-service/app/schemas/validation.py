"""
Schémas Pydantic pour le système de validation à double facteur
"""
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class StatutDemandeModification(str, Enum):
    """Statuts possibles pour une demande de modification après clôture"""
    EN_ATTENTE = "en_attente"      # Demande créée, en attente de validation
    APPROUVEE = "approuvee"        # Demande approuvée par le préfet
    REJETEE = "rejetee"            # Demande rejetée par le préfet
    ANNULEE = "annulee"            # Annulée par le directeur des études
    APPLIQUEE = "appliquee"        # Modification appliquée après approbation


class DemandeModificationNoteBase(BaseModel):
    """Schéma de base pour les demandes de modification de note après clôture"""
    note_id: int
    valeur_actuelle: float
    valeur_proposee: float
    justification: str = Field(
        ..., min_length=10, max_length=500
    )


class DemandeModificationNoteCreate(DemandeModificationNoteBase):
    """Schéma pour la création d'une demande de modification"""
    pass


class DemandeModificationNoteUpdate(BaseModel):
    """Schéma pour la mise à jour d'une demande de modification"""
    statut: StatutDemandeModification
    commentaire_validateur: Optional[str] = Field(
        None, min_length=0, max_length=500
    )


class DemandeModificationNoteResponse(DemandeModificationNoteBase):
    """Schéma pour la réponse d'une demande de modification"""
    id: int
    statut: StatutDemandeModification
    initiateur_id: int
    initiateur_nom: str
    date_creation: datetime
    validateur_id: Optional[int] = None
    validateur_nom: Optional[str] = None
    date_validation: Optional[datetime] = None
    commentaire_validateur: Optional[str] = None
    date_application: Optional[datetime] = None

    class Config:
        orm_mode = True
