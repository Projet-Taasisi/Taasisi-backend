"""
API pour la gestion du catalogue de cours.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from ..db.database import get_async_db
from ..models.cours import CoursCatalogue
from ..schemas.cours import (
    CoursCatalogue as CoursCatalogueSchema,
    CoursCatalogueCreate,
    CoursCatalogueUpdate,
)
from fastapi_cache import FastAPICache
from fastapi_cache.decorator import cache
from ..utils.auth import check_role_in_ecole, verify_token

router = APIRouter()


@router.post(
    "/{ecole_id}",
    response_model=CoursCatalogueSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Crée un nouveau cours dans le catalogue d'une école",
)
async def create_cours_catalogue(
    ecole_id: int,
    cours_catalogue: CoursCatalogueCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Crée un nouveau cours dans le catalogue d'une école.

    Permissions:
    - `admin`
    - `directeur_etudes`
    """
    roles = ["admin", "directeur_etudes"]
    await check_role_in_ecole(token, ecole_id, roles)

    db_cours = CoursCatalogue(**cours_catalogue.dict(), ecole_id=ecole_id)
    db.add(db_cours)
    await db.commit()
    await db.refresh(db_cours)
    await FastAPICache.clear(namespace=f"catalogue:{ecole_id}")
    return db_cours


@router.get(
    "/{ecole_id}",
    response_model=List[CoursCatalogueSchema],
    summary="Récupère tous les cours du catalogue pour une école",
)
@cache(namespace="catalogue:{ecole_id}", expire=900)  # Cache pour 15 minutes
async def get_cours_catalogue_for_ecole(
    ecole_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Récupère tous les cours du catalogue pour une école spécifique.

    Permissions:
    - `admin`
    - `directeur_etudes`
    - `prefet`
    - `secretaire`
    - `enseignant`
    """
    allowed_roles = [
        "admin",
        "directeur_etudes",
        "prefet",
        "secretaire",
        "enseignant",
    ]
    await check_role_in_ecole(token, ecole_id, allowed_roles)

    stmt = select(CoursCatalogue).filter(CoursCatalogue.ecole_id == ecole_id)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get(
    "/{ecole_id}/{catalogue_id}",
    response_model=CoursCatalogueSchema,
    summary="Récupère un cours spécifique du catalogue",
)
async def get_cours_catalogue_by_id(
    ecole_id: int,
    catalogue_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Récupère un cours spécifique du catalogue par son ID.
    """
    roles = ["admin", "directeur_etudes"]
    await check_role_in_ecole(token, ecole_id, roles)
    stmt = select(CoursCatalogue).filter(
        CoursCatalogue.id == catalogue_id,
        CoursCatalogue.ecole_id == ecole_id
    )
    result = await db.execute(stmt)
    cours = result.scalars().first()
    if not cours:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cours non trouvé dans le catalogue.",
        )
    return cours


@router.put(
    "/{ecole_id}/{catalogue_id}",
    response_model=CoursCatalogueSchema,
    summary="Met à jour un cours dans le catalogue",
)
async def update_cours_catalogue(
    ecole_id: int,
    catalogue_id: int,
    cours_update: CoursCatalogueUpdate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Met à jour un cours dans le catalogue.
    """
    roles = ["admin", "directeur_etudes"]
    await check_role_in_ecole(token, ecole_id, roles)
    stmt = select(CoursCatalogue).filter(
        CoursCatalogue.id == catalogue_id,
        CoursCatalogue.ecole_id == ecole_id
    )
    result = await db.execute(stmt)
    db_cours = result.scalars().first()
    if not db_cours:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cours non trouvé."
        )

    update_data = cours_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_cours, key, value)

    await db.commit()
    await db.refresh(db_cours)
    await FastAPICache.clear(namespace=f"catalogue:{ecole_id}")
    return db_cours


@router.delete(
    "/{ecole_id}/{catalogue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprime un cours du catalogue",
)
async def delete_cours_catalogue(
    ecole_id: int,
    catalogue_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Supprime un cours du catalogue (hard delete).
    """
    roles = ["admin", "directeur_etudes"]
    await check_role_in_ecole(token, ecole_id, roles)
    stmt = select(CoursCatalogue).filter(
        CoursCatalogue.id == catalogue_id,
        CoursCatalogue.ecole_id == ecole_id
    )
    result = await db.execute(stmt)
    db_cours = result.scalars().first()
    if not db_cours:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cours non trouvé."
        )

    db.delete(db_cours)
    await db.commit()
    await FastAPICache.clear(namespace=f"catalogue:{ecole_id}")
