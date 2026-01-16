"""
API endpoints pour la gestion de l'emploi du temps (horaires).
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_async_db
from app.dependencies import security
from app.models.cours import Horaire, CoursClasse, JourSemaine
from app.models.ecole import Classe
from app.models.eleve import Eleve
from app.models.classe_eleve import ClasseEleve
from app.schemas import cours as schemas

router = APIRouter(
    prefix="/emplois-temps",
    tags=["Emploi du Temps"],
)

# Accès en lecture pour le personnel éducatif, parents et élèves
ROLES_LECTURE = [
    "admin",
    "directeur_etudes",
    "enseignant",
    "secretaire",
    "parent",
    "eleve",
]


@router.get("/classe/{classe_id}", response_model=List[schemas.Horaire])
async def get_emploi_temps_classe(
    classe_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(ROLES_LECTURE)),
):
    """Récupère l'emploi du temps complet d'une classe."""
    query = (
        select(Horaire)
        .join(CoursClasse)
        .where(CoursClasse.classe_id == classe_id)
        .order_by(Horaire.jour, Horaire.heure_debut)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/enseignant/{enseignant_link_id}", response_model=List[schemas.Horaire])
async def get_emploi_temps_enseignant(
    enseignant_link_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(ROLES_LECTURE)),
):
    """Récupère l'emploi du temps complet d'un enseignant."""
    query = (
        select(Horaire)
        .join(CoursClasse)
        .where(CoursClasse.enseignant_link_id == enseignant_link_id)
        .order_by(Horaire.jour, Horaire.heure_debut)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/eleve/{eleve_id}/today", response_model=List[schemas.Horaire])
async def get_horaire_eleve_today(
    eleve_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(ROLES_LECTURE)),
):
    """Récupère les cours du jour pour un élève spécifique."""
    import datetime

    today = datetime.datetime.now().strftime("%A").lower()

    # Mapping anglais vers français (si nécessaire par JourSemaine enum)
    # Dans cours.py, l'enum est en minuscules français.
    days_map = {
        "monday": "lundi",
        "tuesday": "mardi",
        "wednesday": "mercredi",
        "thursday": "jeudi",
        "friday": "vendredi",
        "saturday": "samedi",
        "sunday": "dimanche",
    }
    jour_fr = days_map.get(today, "lundi")

    # Trouver la classe de l'élève
    query_classe = select(ClasseEleve.classe_id).where(
        ClasseEleve.eleve_id == eleve_id, ClasseEleve.is_active == True
    )
    res_classe = await db.execute(query_classe)
    classe_id = res_classe.scalar_one_or_none()

    if not classe_id:
        return []

    query = (
        select(Horaire)
        .join(CoursClasse)
        .where(CoursClasse.classe_id == classe_id, Horaire.jour == jour_fr)
        .order_by(Horaire.heure_debut)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/", response_model=schemas.Horaire, status_code=status.HTTP_201_CREATED)
async def create_creneau_horaire(
    horaire_data: schemas.HoraireCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes"])
    ),
):
    """Crée un nouveau créneau horaire."""
    db_horaire = Horaire(**horaire_data.dict())
    db.add(db_horaire)
    await db.commit()
    await db.refresh(db_horaire)
    return db_horaire


@router.put("/{id}", response_model=schemas.Horaire)
async def update_creneau_horaire(
    id: int,
    horaire_data: schemas.HoraireUpdate,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes"])
    ),
):
    """Met à jour un créneau horaire existant."""
    db_horaire = await db.get(Horaire, id)
    if not db_horaire:
        raise HTTPException(status_code=404, detail="Créneau non trouvé")

    for key, value in horaire_data.dict().items():
        setattr(db_horaire, key, value)

    await db.commit()
    await db.refresh(db_horaire)
    return db_horaire


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_creneau_horaire(
    id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes"])
    ),
):
    """Supprime un créneau horaire."""
    db_horaire = await db.get(Horaire, id)
    if not db_horaire:
        raise HTTPException(status_code=404, detail="Créneau non trouvé")

    await db.delete(db_horaire)
    await db.commit()
    return None
