"""
Schemas pour le modèle d'association ClasseEleve.
"""

from pydantic import BaseModel
from datetime import date, datetime
from typing import Optional


class ClasseEleveBase(BaseModel):
    classe_id: int
    eleve_id: int
    date_inscription: date
    date_depart: Optional[date] = None


class ClasseEleveCreate(ClasseEleveBase):
    pass


class ClasseEleveUpdate(BaseModel):
    date_depart: Optional[date]


class ClasseEleveRead(ClasseEleveBase):
    id: int
    cree_le: datetime
    modifie_le: datetime

    class Config:
        orm_mode = True
