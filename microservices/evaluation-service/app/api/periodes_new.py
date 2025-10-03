"""API endpoints pour la gestion des périodes académiques.

Ce module implémente les endpoints pour:
- La création et gestion des périodes académiques
- La clôture et publication des périodes
- La vérification des statuts et transitions entre les phases
"""
import logging
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_async_db
from app.models.evaluation_new import StatutPeriode
from app.schemas.periode import (
    Periode,
    PeriodeCreate,
    PeriodeUpdate,
    PeriodeWithStats
)
from app.utils.auth import directeur_etudes_or_higher, verify_token
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant

# Import des services métier
from app.services.periode_service import (
    create_periode,
    get_periodes,
    get_periode_by_id,
    update_periode_statut,
    get_periode_active,
    can_modify_notes
)

# Configuration du logger
logger = logging.getLogger("evaluation-service.periodes")

# Création du routeur - pas de préfixe car il sera ajouté dans base.py
router = APIRouter()


@router.post("/", response_model=Periode, status_code=status.HTTP_201_CREATED)
async def creer_periode(
    periode_data: PeriodeCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """Crée une nouvelle période académique.
    
    Nécessite le rôle de directeur des études ou supérieur.
    """
    try:
        user_id = token.get("user_id")
        tenant_id = token.get("tenant_id", "default")
        
        periode = await create_periode(
            db=db,
            ecole_id=periode_data.ecole_id,
            annee_scolaire_id=periode_data.annee_scolaire_id,
            nom=periode_data.nom,
            description=periode_data.description,
            date_debut=periode_data.date_debut,
            date_fin=periode_data.date_fin,
            est_semestre=periode_data.est_semestre,
            numero=periode_data.numero,
            cree_par=user_id,
            tenant_id=tenant_id
        )
        
        # Invalider le cache pour les requêtes concernant les périodes
        await invalidate_cache_for_tenant("periodes")
        
        return periode
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la création de la période: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la période"
        )


@router.get("/", response_model=List[Periode])
@tenant_aware_cache(expire=300)
async def lister_periodes(
    ecole_id: Optional[int] = Query(None, description="Filtrer par école"),
    annee_scolaire_id: Optional[int] = Query(None, description="Filtrer par année scolaire"),
    est_semestre: Optional[bool] = Query(None, description="Filtrer par type (période ou semestre)"),
    statut: Optional[StatutPeriode] = Query(None, description="Filtrer par statut"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère la liste des périodes filtrées selon les critères."""
    try:
        periodes = await get_periodes(
            db=db,
            ecole_id=ecole_id,
            annee_scolaire_id=annee_scolaire_id,
            est_semestre=est_semestre,
            statut=statut,
            skip=skip,
            limit=limit
        )
        return periodes
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des périodes: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération des périodes"
        )


@router.get("/{periode_id}", response_model=Periode)
@tenant_aware_cache(expire=300)
async def obtenir_periode(
    periode_id: int = Path(..., description="ID de la période"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère une période par son ID."""
    try:
        periode = await get_periode_by_id(db, periode_id)
        if not periode:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Période non trouvée"
            )
        return periode
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de la période: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération de la période"
        )


@router.patch("/{periode_id}/statut", response_model=Periode)
async def mettre_a_jour_statut_periode(
    periode_id: int = Path(..., description="ID de la période"),
    statut: StatutPeriode = Body(..., embed=True, description="Nouveau statut de la période"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """Met à jour le statut d'une période.
    
    Nécessite le rôle de directeur des études ou supérieur.
    """
    try:
        user_id = token.get("user_id")
        
        periode = await update_periode_statut(
            db=db,
            periode_id=periode_id,
            nouveau_statut=statut,
            user_id=user_id
        )
        
        # Invalider le cache pour les requêtes concernant les périodes
        await invalidate_cache_for_tenant("periodes")
        
        return periode
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la mise à jour du statut: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour du statut de la période"
        )


@router.get("/active/{ecole_id}", response_model=Periode)
@tenant_aware_cache(expire=300)
async def obtenir_periode_active(
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère la période active actuelle pour une école."""
    try:
        periode = await get_periode_active(db, ecole_id)
        if not periode:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Aucune période active trouvée pour cette école"
            )
        return periode
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de la période active: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération de la période active"
        )


@router.get("/{periode_id}/peut-modifier-notes", response_model=dict)
@tenant_aware_cache(expire=300)
async def verifier_modification_notes(
    periode_id: int = Path(..., description="ID de la période"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Vérifie si les notes peuvent être modifiées pour une période."""
    try:
        result = await can_modify_notes(db, periode_id)
        return {"peut_modifier": result}
    except Exception as e:
        logger.error(f"Erreur lors de la vérification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la vérification des permissions de modification"
        )
