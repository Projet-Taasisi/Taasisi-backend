from pydantic import BaseModel
from typing import Optional
from datetime import datetime

from app.models.grades import TypeEvaluation


# Base schema for Note
class NoteBase(BaseModel):
    valeur: float
    ponderation: float = 1.0
    appreciation: Optional[str] = None
    type_evaluation: TypeEvaluation
    date_evaluation: datetime
    eleve_id: int
    cours_classe_id: int
    enseignant_link_id: int
    periode_id: int


# Schema for creating a new Note
class NoteCreate(NoteBase):
    pass


# Schema for updating a Note
class NoteUpdate(BaseModel):
    valeur: Optional[float] = None
    ponderation: Optional[float] = None
    appreciation: Optional[str] = None
    type_evaluation: Optional[TypeEvaluation] = None
    date_evaluation: Optional[datetime] = None


# Schema for reading a Note (what is returned from the API)
class Note(NoteBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True
