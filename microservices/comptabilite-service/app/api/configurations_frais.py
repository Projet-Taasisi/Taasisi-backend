"""
API pour la gestion des configurations de frais
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update, delete, and_
from typing import List, Optional
from datetime import datetime, date

from ..db.database import get_async_session
from ..models.comptabilite import ConfigurationFrais as ConfigurationFraisModel
from ..schemas.comptabilite import (
    ConfigurationFrais, 
    ConfigurationFraisCreate, 
    ConfigurationFraisUpdate
)
from ..utils.auth import (
    get_current_user, 
    get_tenant_id, 
    is_comptable
)
from ..utils.cache import (
    cache_configurations_frais,
    invalidate_cache_for_tenant
)

router = APIRouter()

@router.post("/", response_model=ConfigurationFrais, status_code=status.HTTP_201_CREATED)
async def create_configuration_frais(
    configuration: ConfigurationFraisCreate,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Crée une nouvelle configuration de frais
    """
    # Vérifier si une configuration similaire existe déjà
    query = select(ConfigurationFraisModel).where(
        and_(
            ConfigurationFraisModel.categorie_id == configuration.categorie_id,
            ConfigurationFraisModel.annee_scolaire == configuration.annee_scolaire,
            ConfigurationFraisModel.classe_id == configuration.classe_id,
            ConfigurationFraisModel.tenant_id == tenant_id
        )
    )
    
    if configuration.option_id:
        query = query.where(ConfigurationFraisModel.option_id == configuration.option_id)
    
    result = await session.execute(query)
    existing_config = result.scalars().first()
    
    if existing_config:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Une configuration similaire existe déjà pour cette catégorie, année scolaire et classe"
        )
    
    # Créer la nouvelle configuration
    db_configuration = ConfigurationFraisModel(
        **configuration.dict(),
        createur_id=current_user["id"],
        tenant_id=tenant_id
    )
    
    session.add(db_configuration)
    await session.commit()
    await session.refresh(db_configuration)
    
    # Invalider le cache pour ce tenant
    await invalidate_cache_for_tenant(tenant_id, "config_frais*")
    
    return db_configuration

@router.get("/", response_model=List[ConfigurationFrais])
@cache_configurations_frais(expire=3600)  # Cache 1 heure
async def get_configurations_frais(
    request: Request,
    annee_scolaire: Optional[str] = None,
    classe_id: Optional[int] = None,
    option_id: Optional[int] = None,
    categorie_id: Optional[int] = None,
    actives_seulement: bool = True,
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère la liste des configurations de frais selon différents critères
    """
    query = select(ConfigurationFraisModel).where(
        ConfigurationFraisModel.tenant_id == tenant_id
    )
    
    if annee_scolaire:
        query = query.where(ConfigurationFraisModel.annee_scolaire == annee_scolaire)
    
    if classe_id:
        query = query.where(ConfigurationFraisModel.classe_id == classe_id)
    
    if option_id:
        query = query.where(ConfigurationFraisModel.option_id == option_id)
    
    if categorie_id:
        query = query.where(ConfigurationFraisModel.categorie_id == categorie_id)
    
    if actives_seulement:
        query = query.where(ConfigurationFraisModel.est_actif == True)
    
    query = query.offset(skip).limit(limit)
    result = await session.execute(query)
    configurations = result.scalars().all()
    
    return configurations

@router.get("/{configuration_id}", response_model=ConfigurationFrais)
async def get_configuration_frais(
    configuration_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère une configuration de frais par son ID
    """
    query = select(ConfigurationFraisModel).where(
        and_(
            ConfigurationFraisModel.id == configuration_id,
            ConfigurationFraisModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    configuration = result.scalars().first()
    
    if not configuration:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration de frais {configuration_id} non trouvée"
        )
    
    return configuration

@router.put("/{configuration_id}", response_model=ConfigurationFrais)
async def update_configuration_frais(
    configuration_id: int,
    configuration_update: ConfigurationFraisUpdate,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Met à jour une configuration de frais
    """
    # Vérifier si la configuration existe
    query = select(ConfigurationFraisModel).where(
        and_(
            ConfigurationFraisModel.id == configuration_id,
            ConfigurationFraisModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    configuration = result.scalars().first()
    
    if not configuration:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration de frais {configuration_id} non trouvée"
        )
    
    # Mettre à jour les champs modifiables
    update_data = configuration_update.dict(exclude_unset=True)
    update_data["date_modification"] = datetime.utcnow()
    
    await session.execute(
        update(ConfigurationFraisModel)
        .where(
            and_(
                ConfigurationFraisModel.id == configuration_id,
                ConfigurationFraisModel.tenant_id == tenant_id
            )
        )
        .values(**update_data)
    )
    
    await session.commit()
    
    # Récupérer la configuration mise à jour
    result = await session.execute(query)
    updated_configuration = result.scalars().first()
    
    return updated_configuration

@router.delete("/{configuration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_configuration_frais(
    configuration_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Supprime une configuration de frais (désactivation logique)
    """
    # Vérifier si la configuration existe
    query = select(ConfigurationFraisModel).where(
        and_(
            ConfigurationFraisModel.id == configuration_id,
            ConfigurationFraisModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    configuration = result.scalars().first()
    
    if not configuration:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration de frais {configuration_id} non trouvée"
        )
    
    # Désactiver la configuration au lieu de la supprimer physiquement
    await session.execute(
        update(ConfigurationFraisModel)
        .where(
            and_(
                ConfigurationFraisModel.id == configuration_id,
                ConfigurationFraisModel.tenant_id == tenant_id
            )
        )
        .values(
            est_actif=False,
            date_modification=datetime.utcnow()
        )
    )
    
    await session.commit()
    
    return None

@router.get("/classe/{classe_id}/annee/{annee_scolaire}", response_model=List[ConfigurationFrais])
async def get_configurations_frais_par_classe_et_annee(
    classe_id: int,
    annee_scolaire: str,
    option_id: Optional[int] = None,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère toutes les configurations de frais pour une classe et une année scolaire spécifiques
    """
    query = select(ConfigurationFraisModel).where(
        and_(
            ConfigurationFraisModel.classe_id == classe_id,
            ConfigurationFraisModel.annee_scolaire == annee_scolaire,
            ConfigurationFraisModel.est_actif == True,
            ConfigurationFraisModel.tenant_id == tenant_id
        )
    )
    
    if option_id:
        query = query.where(ConfigurationFraisModel.option_id == option_id)
    
    result = await session.execute(query)
    configurations = result.scalars().all()
    
    return configurations
