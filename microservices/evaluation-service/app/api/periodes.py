"""API endpoints pour la gestion des périodes d'évaluation.

Ce module fournit des endpoints pour gérer les périodes académiques,
leur statut (active, en cours, clôturée), et les dates importantes associées.

Chaque période représente une unité de temps durant laquelle des évaluations
peuvent être réalisées et des notes attribuées.
"""
import logging
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_async_db
from app.models.evaluation import Periode, StatutPeriode
from app.schemas.evaluation import (
    Periode as PeriodeSchema,
    PeriodeCreate,
    PeriodeUpdate,
)
from app.utils.auth import verify_token, directeur_etudes_or_higher
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant

# Configuration du logger
logger = logging.getLogger("evaluation-service.periodes")

# Création du routeur - pas de préfixe car il sera ajouté dans base.py
router = APIRouter()


@router.post("/", response_model=PeriodeSchema, status_code=status.HTTP_201_CREATED)
async def create_periode(
    periode: PeriodeCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Crée une nouvelle période d'évaluation.
    
    Nécessite le rôle de directeur des études ou supérieur.
    """
    try:
        # Création de la nouvelle période
        db_periode = Periode(**periode.dict())
        db.add(db_periode)
        await db.commit()
        await db.refresh(db_periode)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(periode.tenant_id, "periodes*")
        
        return db_periode
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une période avec ces informations existe déjà"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la création d'une période: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la période"
        )


@router.get("/", response_model=List[PeriodeSchema])
@tenant_aware_cache(expire=300)
async def get_periodes(
    annee_scolaire_id: Optional[int] = Query(
        None, description="Filtrer par année scolaire"
    ),
    est_semestre: Optional[bool] = Query(
        None, description="Filtrer par type (période ou semestre)"
    ),
    statut: Optional[StatutPeriode] = Query(
        None, description="Filtrer par statut"
    ),
    skip: int = Query(
        0, ge=0, description="Nombre d'éléments à sauter"
    ),
    limit: int = Query(
        100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"
    ),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des périodes d'évaluation.
    
    Possibilité de filtrer par année scolaire, type et statut.
    """
    # Construire la requête avec select
    query = select(Periode)
    
    # Application des filtres
    if annee_scolaire_id is not None:
        query = query.where(Periode.annee_scolaire_id == annee_scolaire_id)
    
    if est_semestre is not None:
        query = query.where(Periode.est_semestre == est_semestre)
    
    if statut is not None:
        query = query.where(Periode.statut == statut)
    
    # Tri par numéro de période
    query = query.order_by(Periode.annee_scolaire_id.desc(), Periode.numero)
    
    # Pagination
    query = query.offset(skip).limit(limit)
    
    # Exécuter la requête
    result = await db.execute(query)
    periodes = result.scalars().all()
    
    return periodes


@router.get("/{periode_id}", response_model=PeriodeSchema)
@tenant_aware_cache(expire=300)
async def get_periode(
    periode_id: int = Path(..., description="ID de la période"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une période d'évaluation par son ID.
    """
    # Exécuter la requête
    query = select(Periode).where(Periode.id == periode_id)
    result = await db.execute(query)
    db_periode = result.scalar_one_or_none()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    return db_periode


@router.put("/{periode_id}", response_model=PeriodeSchema)
async def update_periode(
    periode_id: int = Path(..., description="ID de la période"),
    periode_update: PeriodeUpdate = Depends(),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Met à jour une période d'évaluation.
    
    Nécessite le rôle de directeur des études ou supérieur.
    """
    # Récupérer la période
    query = select(Periode).where(Periode.id == periode_id)
    result = await db.execute(query)
    db_periode = result.scalar_one_or_none()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Mise à jour des champs
    update_data = periode_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_periode, key, value)
    
    try:
        await db.commit()
        await db.refresh(db_periode)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_periode.tenant_id, "periodes*")
        
        return db_periode
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une période: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de la période"
        )


@router.put("/{periode_id}/statut", response_model=PeriodeSchema)
async def update_periode_statut(
    periode_id: int = Path(..., description="ID de la période"),
    statut: StatutPeriode = Query(..., description="Nouveau statut de la période"),
    date_publication: Optional[date] = Query(
        None, description="Date de publication (obligatoire pour le statut PUBLIEE)"
    ),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Met à jour le statut d'une période d'évaluation.
    
    Nécessite le rôle de directeur des études ou supérieur.
    """
    # Récupérer la période
    query = select(Periode).where(Periode.id == periode_id)
    result = await db.execute(query)
    db_periode = result.scalar_one_or_none()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Vérification pour le statut PUBLIEE
    if statut == StatutPeriode.PUBLIEE and date_publication is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La date de publication est requise pour le statut PUBLIEE"
        )
    
    # Mise à jour du statut
    db_periode.statut = statut
    
    # Mise à jour de la date de publication si nécessaire
    if date_publication is not None:
        db_periode.date_publication = date_publication
    
    try:
        await db.commit()
        await db.refresh(db_periode)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_periode.tenant_id, "periodes*")
        
        return db_periode
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la mise à jour du statut d'une période: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour du statut de la période"
        )


@router.get("/current", response_model=PeriodeSchema)
@tenant_aware_cache(expire=300)
async def get_current_periode(
    annee_scolaire_id: int = Query(..., description="ID de l'année scolaire"),
    est_semestre: bool = Query(
        False, description="Récupérer le semestre en cours (True) ou la période en cours (False)"
    ),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la période ou le semestre en cours pour une année scolaire donnée.
    """
    today = date.today()
    
    # Recherche de la période en cours
    query = select(Periode).where(
        Periode.annee_scolaire_id == annee_scolaire_id,
        Periode.est_semestre == est_semestre,
        Periode.date_debut <= today,
        Periode.date_fin >= today
    )
    result = await db.execute(query)
    periode = result.scalar_one_or_none()
    
    if periode is None:
        # Si aucune période n'est en cours, on retourne la prochaine période
        query = select(Periode).where(
            Periode.annee_scolaire_id == annee_scolaire_id,
            Periode.est_semestre == est_semestre,
            Periode.date_debut > today
        ).order_by(Periode.date_debut)
        result = await db.execute(query)
        periode = result.scalar_one_or_none()
        
        if periode is None:
            # Si aucune période future, on retourne la dernière période
            query = select(Periode).where(
                Periode.annee_scolaire_id == annee_scolaire_id,
                Periode.est_semestre == est_semestre
            ).order_by(Periode.date_fin.desc())
            result = await db.execute(query)
            periode = result.scalar_one_or_none()
            
            if periode is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Aucune période trouvée pour cette année scolaire"
                )
    
    return periode
