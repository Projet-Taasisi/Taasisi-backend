"""
API pour la gestion des cours assignés aux classes.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ..db.database import get_async_db
from ..models.cours import CoursClasse
from ..models.ecole import Classe
from ..schemas.cours import (
    CoursClasse as CoursClasseSchema,
    CoursClasseCreate,
    CoursClasseUpdate,
)
from ..utils.auth import check_role_in_ecole, verify_token

router = APIRouter()


@router.post(
    "/{classe_id}/cours",
    response_model=CoursClasseSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Assigne un cours du catalogue à une classe",
)
async def assign_cours_to_classe(
    classe_id: int,
    cours_assign: CoursClasseCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Assigne un cours du catalogue à une classe.

    Permissions:
    - `admin`
    - `directeur_etudes`
    """
    stmt = select(Classe).filter(Classe.id == classe_id)
    result = await db.execute(stmt)
    classe = result.scalars().first()
    if not classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Classe non trouvée"
        )

    await check_role_in_ecole(
        token, classe.ecole_id, ["admin", "directeur_etudes"]
    )

    db_cours_classe = CoursClasse(**cours_assign.dict(), classe_id=classe_id)
    db.add(db_cours_classe)
    await db.commit()
    await db.refresh(db_cours_classe)
    return db_cours_classe


@router.get(
    "/{classe_id}/cours",
    response_model=List[CoursClasseSchema],
    summary="Récupère tous les cours assignés à une classe",
)
async def get_cours_for_classe(
    classe_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Récupère tous les cours assignés à une classe.

    Permissions:
    - `admin`, `directeur_etudes`, `prefet`, `secretaire`, `enseignant`, `titulaire`
    """
    stmt = select(Classe).filter(Classe.id == classe_id)
    result = await db.execute(stmt)
    classe = result.scalars().first()
    if not classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Classe non trouvée"
        )

    allowed_roles = [
        "admin",
        "directeur_etudes",
        "prefet",
        "secretaire",
        "enseignant",
        "titulaire",
    ]
    await check_role_in_ecole(token, classe.ecole_id, allowed_roles)

    stmt = select(CoursClasse).filter(CoursClasse.classe_id == classe_id)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get(
    "/cours/{cours_classe_id}",
    response_model=CoursClasseSchema,
    summary="Récupère un cours assigné spécifique par son ID",
)
async def get_cours_classe_by_id(
    cours_classe_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Récupère un cours assigné spécifique par son ID.
    """
    stmt = select(CoursClasse).filter(CoursClasse.id == cours_classe_id)
    result = await db.execute(stmt)
    cours_classe = result.scalars().first()
    if not cours_classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cours assigné non trouvé."
        )

    await check_role_in_ecole(
        token, cours_classe.classe.ecole_id, ["admin", "directeur_etudes"]
    )
    return cours_classe


@router.put(
    "/cours/{cours_classe_id}",
    response_model=CoursClasseSchema,
    summary="Met à jour une assignation de cours",
)
async def update_cours_classe(
    cours_classe_id: int,
    cours_update: CoursClasseUpdate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Met à jour une assignation de cours.
    """
    stmt = select(CoursClasse).filter(CoursClasse.id == cours_classe_id)
    result = await db.execute(stmt)
    db_cours_classe = result.scalars().first()
    if not db_cours_classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cours assigné non trouvé."
        )

    await check_role_in_ecole(
        token, db_cours_classe.classe.ecole_id, ["admin", "directeur_etudes"]
    )

    update_data = cours_update.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_cours_classe, field, value)

    await db.commit()
    await db.refresh(db_cours_classe)
    return db_cours_classe


@router.delete(
    "/cours/{cours_classe_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime une assignation de cours",
)
async def delete_cours_classe(
    cours_classe_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Supprime une assignation de cours.
    """
    stmt = select(CoursClasse).filter(CoursClasse.id == cours_classe_id)
    result = await db.execute(stmt)
    db_cours_classe = result.scalars().first()
    if not db_cours_classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cours assigné non trouvé."
        )

    await check_role_in_ecole(
        token, db_cours_classe.classe.ecole_id, ["admin", "directeur_etudes"]
    )

    db.delete(db_cours_classe)
    await db.commit()
