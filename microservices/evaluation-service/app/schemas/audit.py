"""
Schémas Pydantic pour l'audit et la traçabilité
"""
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class AuditNoteBase(BaseModel):
    """Schéma de base pour l'audit des notes"""
    note_id: int
    valeur_precedente: Optional[float] = None
    valeur_nouvelle: float
    motif: Optional[str] = Field(None, description="Justification de la modification")
    modifie_par_id: int
    modifie_par_role: str
    ip_address: Optional[str] = None


class AuditNoteCreate(AuditNoteBase):
    """Schéma pour la création d'un enregistrement d'audit"""
    pass


class AuditNote(AuditNoteBase):
    """Schéma pour la réponse audit"""
    id: int
    modifie_le: datetime

    class Config:
        orm_mode = True


class JustificationModification(BaseModel):
    """Schéma pour la justification obligatoire lors de modification de note"""
    motif: str = Field(..., 
                       description="Justification obligatoire pour la modification", 
                       min_length=10, 
                       max_length=500)
