"""API endpoints pour la gestion des bulletins et des résultats par cours.

Ce module implémente les endpoints pour:
- La création et la gestion des bulletins scolaires
- La génération automatique de bulletins par classe
- La publication des bulletins aux parents
- La consultation des résultats par cours
"""
import logging
from datetime import date
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_async_db
from app.schemas.evaluation import (
    Bulletin as BulletinSchema,
    BulletinCreate,
    BulletinUpdate,
    BulletinDetail,
    ResultatCours as ResultatCoursSchema,
    ResultatCoursCreate
)
from app.utils.auth import verify_token, titulaire_or_higher, directeur_etudes_or_higher
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant

# Import des services métier
from app.services.bulletin_service import (
    create_new_bulletin,
    get_bulletin_by_id,
    calculate_class_rankings,
    publish_bulletins_for_period,
    generate_bulletins_for_class
)

# Configuration du logger
logger = logging.getLogger("evaluation-service.bulletins")

# Création du routeur - pas de préfixe car il sera ajouté dans base.py
router = APIRouter()


@router.post("/", response_model=BulletinSchema, status_code=status.HTTP_201_CREATED)
async def create_bulletin(
    bulletin: BulletinCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """Crée un nouveau bulletin.
    
    Nécessite le rôle de titulaire ou supérieur.
    """
    try:
        user_id = token.get("user_id")
        new_bulletin = await create_new_bulletin(db, bulletin, user_id)
        
        # Invalider le cache pour les requêtes concernant les bulletins
        await invalidate_cache_for_tenant("bulletins")
        
        return new_bulletin
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la création du bulletin: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création du bulletin"
        )


@router.get("/", response_model=List[BulletinSchema])
@tenant_aware_cache(expire=300)
async def get_bulletins(
    eleve_id: Optional[int] = Query(None, description="Filtrer par élève"),
    classe_id: Optional[int] = Query(None, description="Filtrer par classe"),
    periode_id: Optional[int] = Query(None, description="Filtrer par période"),
    est_publie: Optional[bool] = Query(None, description="Filtrer par statut de publication"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère la liste des bulletins.
    
    Possibilité de filtrer par élève, classe, période et statut.
    """
    try:
        # Construire la requête de base avec joinedload pour éviter DetachedInstanceError
        query = db.query(Bulletin).options(
            joinedload(Bulletin.periode),
            joinedload(Bulletin.classe),
            joinedload(Bulletin.eleve)
        )
        
        # Filtrer par élève si spécifié
        if eleve_id:
            query = query.filter(Bulletin.eleve_id == eleve_id)
        
        # Filtrer par classe si spécifié
        if classe_id:
            query = query.filter(Bulletin.classe_id == classe_id)
        
        # Filtrer par période si spécifié
        if periode_id:
            query = query.filter(Bulletin.periode_id == periode_id)
        
        # Filtrer par statut de publication si spécifié
        if est_publie is not None:
            query = query.filter(Bulletin.est_publie == est_publie)
        
        # Appliquer la pagination
        query = query.order_by(desc(Bulletin.date_creation)).offset(skip).limit(limit)
        
        # Exécuter la requête
        bulletins = query.all()
        
        return bulletins
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des bulletins: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération des bulletins"
        )


@router.get("/{bulletin_id}", response_model=BulletinDetail)
@tenant_aware_cache(expire=300)
async def get_bulletin(
    bulletin_id: int = Path(..., description="ID du bulletin"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère un bulletin par son ID avec des détails supplémentaires."""
    try:
        bulletin = await get_bulletin_by_id(db, bulletin_id)
        return bulletin
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la récupération du bulletin: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération du bulletin"
        )


@router.patch("/{bulletin_id}", response_model=BulletinSchema)
async def update_bulletin(
    bulletin_id: int = Path(..., description="ID du bulletin"),
    bulletin_update: BulletinUpdate = Body(...),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """Met à jour un bulletin.
    
    Nécessite le rôle de titulaire ou supérieur.
    """
    try:
        # Récupérer le bulletin à mettre à jour
        bulletin = db.query(Bulletin).filter(Bulletin.id == bulletin_id).first()
        if not bulletin:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Bulletin non trouvé"
            )
        
        # Mettre à jour les champs
        for field, value in bulletin_update.dict(exclude_unset=True).items():
            setattr(bulletin, field, value)
        
        db.commit()
        db.refresh(bulletin)
        
        # Invalider le cache
        await invalidate_cache_for_tenant("bulletins")
        
        return bulletin
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour du bulletin: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour du bulletin"
        )


@router.post("/generer-bulletins/{periode_id}/{classe_id}", status_code=status.HTTP_200_OK)
async def generer_bulletins(
    periode_id: int = Path(..., description="ID de la période"),
    classe_id: int = Path(..., description="ID de la classe"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """Génère les bulletins pour tous les élèves d'une classe pour une période donnée.
    
    Calcule automatiquement les moyennes, les rangs et les mentions.
    Nécessite le rôle de titulaire ou supérieur.
    """
    try:
        user_id = token.get("user_id")
        
        # Exécuter en tâche de fond pour ne pas bloquer la réponse API
        background_tasks.add_task(
            generate_bulletins_for_class,
            db=db,
            periode_id=periode_id,
            classe_id=classe_id,
            user_id=user_id
        )
        
        return {
            "status": "success",
            "message": "Génération des bulletins en cours"
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la génération des bulletins: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la génération des bulletins"
        )


@router.post("/calculer-rangs/{periode_id}", status_code=status.HTTP_200_OK)
async def calculer_rangs(
    periode_id: int = Path(..., description="ID de la période"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """Calcule les rangs des élèves pour tous les bulletins d'une période donnée.
    
    Nécessite le rôle de titulaire ou supérieur.
    """
    try:
        count = await calculate_class_rankings(db, periode_id)
        
        # Invalider le cache
        await invalidate_cache_for_tenant("bulletins")
        
        return {
            "status": "success",
            "message": f"{count} bulletins mis à jour avec les rangs calculés"
        }
    except Exception as e:
        logger.error(f"Erreur lors du calcul des rangs: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du calcul des rangs"
        )


@router.post("/publier/{periode_id}", status_code=status.HTTP_200_OK)
async def publier_bulletins(
    periode_id: int = Path(..., description="ID de la période"),
    classe_id: Optional[int] = Query(None, description="ID de la classe (optionnel)"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """Publie les bulletins pour une période donnée.
    
    Si classe_id est fourni, publie uniquement les bulletins de cette classe.
    Nécessite le rôle de directeur des études ou supérieur.
    """
    try:
        user_id = token.get("user_id")
        
        # Exécuter en tâche de fond pour ne pas bloquer la réponse API
        background_tasks.add_task(
            publish_bulletins_for_period,
            db=db,
            periode_id=periode_id,
            classe_id=classe_id,
            user_id=user_id
        )
        
        return {
            "status": "success",
            "message": "Publication des bulletins en cours"
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la publication des bulletins: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la publication des bulletins"
        )


@router.get("/eleve/{eleve_id}/annee/{annee_scolaire_id}", response_model=List[BulletinDetail])
@tenant_aware_cache(expire=600)
async def get_bulletins_eleve_annee(
    eleve_id: int = Path(..., description="ID de l'élève"),
    annee_scolaire_id: int = Path(..., description="ID de l'année scolaire"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère tous les bulletins d'un élève pour une année scolaire donnée."""
    try:
        # Récupérer les bulletins avec joinedload
        bulletins = db.query(Bulletin).options(
            joinedload(Bulletin.periode),
            joinedload(Bulletin.classe)
        ).filter(
            Bulletin.eleve_id == eleve_id,
            Bulletin.annee_scolaire_id == annee_scolaire_id
        ).order_by(Bulletin.periode_id).all()
        
        # Pour chaque bulletin, récupérer les détails
        resultats = []
        for bulletin in bulletins:
            details = await get_bulletin_by_id(db, bulletin.id)
            resultats.append(details)
        
        return resultats
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des bulletins: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération des bulletins"
        )
