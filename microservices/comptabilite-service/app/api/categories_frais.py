"""
API pour la gestion des catégories de frais
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update, delete, and_
from typing import List, Optional
from datetime import datetime

from ..db.database import get_async_session
from ..models.comptabilite import CategorieFrais as CategorieFraisModel
from ..schemas.comptabilite import (
    CategorieFrais, 
    CategorieFraisCreate, 
    CategorieFraisUpdate
)
from ..utils.auth import (
    get_current_user, 
    get_tenant_id, 
    is_comptable
)

router = APIRouter()

@router.post("/", response_model=CategorieFrais, status_code=status.HTTP_201_CREATED)
async def create_categorie_frais(
    categorie: CategorieFraisCreate,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Crée une nouvelle catégorie de frais
    """
    db_categorie = CategorieFraisModel(
        **categorie.dict(),
        createur_id=current_user["id"],
        tenant_id=tenant_id
    )
    
    session.add(db_categorie)
    await session.commit()
    await session.refresh(db_categorie)
    
    return db_categorie

@router.get("/", response_model=List[CategorieFrais])
async def get_categories_frais(
    actives_seulement: bool = True,
    type_frais: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère la liste des catégories de frais
    """
    query = select(CategorieFraisModel).where(
        CategorieFraisModel.tenant_id == tenant_id
    )
    
    if actives_seulement:
        query = query.where(CategorieFraisModel.est_actif == True)
    
    if type_frais:
        query = query.where(CategorieFraisModel.type_frais == type_frais)
    
    query = query.offset(skip).limit(limit)
    result = await session.execute(query)
    categories = result.scalars().all()
    
    return categories

@router.get("/{categorie_id}", response_model=CategorieFrais)
async def get_categorie_frais(
    categorie_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère une catégorie de frais par son ID
    """
    query = select(CategorieFraisModel).where(
        and_(
            CategorieFraisModel.id == categorie_id,
            CategorieFraisModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    categorie = result.scalars().first()
    
    if not categorie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catégorie de frais {categorie_id} non trouvée"
        )
    
    return categorie

@router.put("/{categorie_id}", response_model=CategorieFrais)
async def update_categorie_frais(
    categorie_id: int,
    categorie_update: CategorieFraisUpdate,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Met à jour une catégorie de frais
    """
    # Vérifier si la catégorie existe
    query = select(CategorieFraisModel).where(
        and_(
            CategorieFraisModel.id == categorie_id,
            CategorieFraisModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    categorie = result.scalars().first()
    
    if not categorie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catégorie de frais {categorie_id} non trouvée"
        )
    
    # Mettre à jour les champs modifiables
    update_data = categorie_update.dict(exclude_unset=True)
    update_data["date_modification"] = datetime.utcnow()
    
    await session.execute(
        update(CategorieFraisModel)
        .where(
            and_(
                CategorieFraisModel.id == categorie_id,
                CategorieFraisModel.tenant_id == tenant_id
            )
        )
        .values(**update_data)
    )
    
    await session.commit()
    
    # Récupérer la catégorie mise à jour
    result = await session.execute(query)
    updated_categorie = result.scalars().first()
    
    return updated_categorie

@router.delete("/{categorie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_categorie_frais(
    categorie_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Supprime une catégorie de frais (désactivation logique)
    """
    # Vérifier si la catégorie existe
    query = select(CategorieFraisModel).where(
        and_(
            CategorieFraisModel.id == categorie_id,
            CategorieFraisModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    categorie = result.scalars().first()
    
    if not categorie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catégorie de frais {categorie_id} non trouvée"
        )
    
    # Désactiver la catégorie au lieu de la supprimer physiquement
    await session.execute(
        update(CategorieFraisModel)
        .where(
            and_(
                CategorieFraisModel.id == categorie_id,
                CategorieFraisModel.tenant_id == tenant_id
            )
        )
        .values(
            est_actif=False,
            date_modification=datetime.utcnow()
        )
    )
    
    await session.commit()
    
    return None
