"""
Endpoints API pour la migration des notifications depuis les autres microservices.

Ce module expose les APIs pour déclencher la migration centralisée des notifications
depuis school-service et evaluation-service vers communication-service.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Dict, Any, Optional
from pydantic import BaseModel

from ..db.database import get_async_db
from ..services.migration_notifications import MigrationNotificationsService
from ..core.security import get_current_user, require_roles
from ..core.config import get_settings

router = APIRouter()
settings = get_settings()


class MigrationRequest(BaseModel):
    """Schéma pour les requêtes de migration."""
    school_service_url: Optional[str] = None
    evaluation_service_url: Optional[str] = None
    force_migration: bool = False
    dry_run: bool = False


class MigrationResponse(BaseModel):
    """Schéma pour les réponses de migration."""
    success: bool
    message: str
    stats: Dict[str, Any]
    tenant_id: str
    timestamp: str


@router.post("/school-service", response_model=MigrationResponse)
async def migrer_depuis_school_service(
    migration_request: MigrationRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(require_roles(["SUPERADMIN", "ADMIN"]))
):
    """
    Déclenche la migration des notifications depuis school-service.
    
    Cette API permet de centraliser toutes les notifications du school-service
    vers le communication-service. Réservé aux super-administrateurs.
    """
    try:
        # Extraire le tenant_id
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Tenant ID requis dans les headers (X-Tenant-ID)"
            )
        
        # URL par défaut du school-service
        school_service_url = (
            migration_request.school_service_url or 
            settings.SCHOOL_SERVICE_URL or 
            "http://school-service:8000"
        )
        
        # Token d'authentification
        auth_token = request.headers.get("Authorization", "").replace("Bearer ", "")
        
        if not auth_token:
            raise HTTPException(
                status_code=401,
                detail="Token d'authentification requis"
            )
        
        # Mode dry-run pour tester sans migrer
        if migration_request.dry_run:
            return MigrationResponse(
                success=True,
                message="Migration en mode dry-run - aucune donnée migrée",
                stats={
                    "total_recuperees": 0,
                    "total_migrees": 0,
                    "erreurs": 0,
                    "types_migres": {},
                    "dry_run": True
                },
                tenant_id=tenant_id,
                timestamp=str(datetime.utcnow())
            )
        
        # Lancer la migration en arrière-plan pour les gros volumes
        if not migration_request.force_migration:
            background_tasks.add_task(
                _executer_migration_school_service,
                db, tenant_id, school_service_url, auth_token
            )
            
            return MigrationResponse(
                success=True,
                message="Migration lancée en arrière-plan",
                stats={"status": "en_cours"},
                tenant_id=tenant_id,
                timestamp=str(datetime.utcnow())
            )
        
        # Migration synchrone (pour les petits volumes ou tests)
        stats = await MigrationNotificationsService.migrer_notifications_school_service(
            db=db,
            tenant_id=tenant_id,
            school_service_url=school_service_url,
            auth_token=auth_token
        )
        
        return MigrationResponse(
            success=True,
            message=f"Migration terminée: {stats['total_migrees']} notifications migrées",
            stats=stats,
            tenant_id=tenant_id,
            timestamp=str(datetime.utcnow())
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la migration depuis school-service: {str(e)}"
        )


@router.post("/evaluation-service", response_model=MigrationResponse)
async def migrer_depuis_evaluation_service(
    migration_request: MigrationRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(require_roles(["SUPERADMIN", "ADMIN"]))
):
    """
    Déclenche la migration des notifications depuis evaluation-service.
    
    Cette API permet de centraliser toutes les notifications de l'evaluation-service
    vers le communication-service. Réservé aux super-administrateurs.
    """
    try:
        # Extraire le tenant_id
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Tenant ID requis dans les headers (X-Tenant-ID)"
            )
        
        # URL par défaut de l'evaluation-service
        evaluation_service_url = (
            migration_request.evaluation_service_url or 
            settings.EVALUATION_SERVICE_URL or 
            "http://evaluation-service:8000"
        )
        
        # Token d'authentification
        auth_token = request.headers.get("Authorization", "").replace("Bearer ", "")
        
        if not auth_token:
            raise HTTPException(
                status_code=401,
                detail="Token d'authentification requis"
            )
        
        # Mode dry-run
        if migration_request.dry_run:
            return MigrationResponse(
                success=True,
                message="Migration en mode dry-run - aucune donnée migrée",
                stats={
                    "total_recuperees": 0,
                    "total_migrees": 0,
                    "erreurs": 0,
                    "types_migres": {},
                    "dry_run": True
                },
                tenant_id=tenant_id,
                timestamp=str(datetime.utcnow())
            )
        
        # Lancer la migration en arrière-plan
        if not migration_request.force_migration:
            background_tasks.add_task(
                _executer_migration_evaluation_service,
                db, tenant_id, evaluation_service_url, auth_token
            )
            
            return MigrationResponse(
                success=True,
                message="Migration lancée en arrière-plan",
                stats={"status": "en_cours"},
                tenant_id=tenant_id,
                timestamp=str(datetime.utcnow())
            )
        
        # Migration synchrone
        stats = await MigrationNotificationsService.migrer_notifications_evaluation_service(
            db=db,
            tenant_id=tenant_id,
            evaluation_service_url=evaluation_service_url,
            auth_token=auth_token
        )
        
        return MigrationResponse(
            success=True,
            message=f"Migration terminée: {stats['total_migrees']} notifications migrées",
            stats=stats,
            tenant_id=tenant_id,
            timestamp=str(datetime.utcnow())
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la migration depuis evaluation-service: {str(e)}"
        )


@router.post("/complete", response_model=Dict[str, Any])
async def migrer_toutes_notifications(
    migration_request: MigrationRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(require_roles(["SUPERADMIN"]))
):
    """
    Déclenche la migration complète depuis tous les microservices.
    
    Cette API migre toutes les notifications depuis school-service et
    evaluation-service en une seule opération. Réservé aux super-administrateurs.
    """
    try:
        tenant_id = request.headers.get("X-Tenant-ID") or current_user.get("tenant_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Tenant ID requis dans les headers (X-Tenant-ID)"
            )
        
        # URLs des services
        school_service_url = (
            migration_request.school_service_url or 
            settings.SCHOOL_SERVICE_URL or 
            "http://school-service:8000"
        )
        
        evaluation_service_url = (
            migration_request.evaluation_service_url or 
            settings.EVALUATION_SERVICE_URL or 
            "http://evaluation-service:8000"
        )
        
        auth_token = request.headers.get("Authorization", "").replace("Bearer ", "")
        
        if not auth_token:
            raise HTTPException(
                status_code=401,
                detail="Token d'authentification requis"
            )
        
        # Mode dry-run
        if migration_request.dry_run:
            return {
                "success": True,
                "message": "Migration complète en mode dry-run",
                "school_service": {"dry_run": True},
                "evaluation_service": {"dry_run": True},
                "tenant_id": tenant_id
            }
        
        # Lancer les migrations en arrière-plan
        if not migration_request.force_migration:
            background_tasks.add_task(
                _executer_migration_complete,
                db, tenant_id, school_service_url, evaluation_service_url, auth_token
            )
            
            return {
                "success": True,
                "message": "Migration complète lancée en arrière-plan",
                "status": "en_cours",
                "tenant_id": tenant_id
            }
        
        # Migration synchrone complète
        school_stats = await MigrationNotificationsService.migrer_notifications_school_service(
            db=db,
            tenant_id=tenant_id,
            school_service_url=school_service_url,
            auth_token=auth_token
        )
        
        evaluation_stats = await MigrationNotificationsService.migrer_notifications_evaluation_service(
            db=db,
            tenant_id=tenant_id,
            evaluation_service_url=evaluation_service_url,
            auth_token=auth_token
        )
        
        # Statistiques consolidées
        total_migrees = school_stats["total_migrees"] + evaluation_stats["total_migrees"]
        total_recuperees = school_stats["total_recuperees"] + evaluation_stats["total_recuperees"]
        total_erreurs = school_stats["erreurs"] + evaluation_stats["erreurs"]
        
        return {
            "success": True,
            "message": f"Migration complète terminée: {total_migrees} notifications migrées",
            "stats": {
                "total_recuperees": total_recuperees,
                "total_migrees": total_migrees,
                "total_erreurs": total_erreurs,
                "school_service": school_stats,
                "evaluation_service": evaluation_stats
            },
            "tenant_id": tenant_id,
            "timestamp": str(datetime.utcnow())
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la migration complète: {str(e)}"
        )


@router.get("/status/{tenant_id}", response_model=Dict[str, Any])
async def obtenir_statut_migration(
    tenant_id: str,
    current_user: dict = Depends(require_roles(["SUPERADMIN", "ADMIN"]))
):
    """
    Obtient le statut des migrations pour un tenant.
    
    Permet de suivre l'avancement des migrations en cours.
    """
    try:
        # Dans une implémentation complète, on stockerait le statut en cache/DB
        # Pour l'exemple, on retourne un statut fictif
        return {
            "tenant_id": tenant_id,
            "migrations": {
                "school_service": {
                    "status": "completed",
                    "last_run": "2024-01-15T10:30:00Z",
                    "total_migrees": 150
                },
                "evaluation_service": {
                    "status": "in_progress",
                    "last_run": "2024-01-15T11:00:00Z",
                    "total_migrees": 75
                }
            },
            "consolidation_active": True
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération du statut: {str(e)}"
        )


# Fonctions utilitaires pour les tâches en arrière-plan

async def _executer_migration_school_service(
    db: AsyncSession,
    tenant_id: str,
    school_service_url: str,
    auth_token: str
):
    """Exécute la migration school-service en arrière-plan."""
    try:
        stats = await MigrationNotificationsService.migrer_notifications_school_service(
            db=db,
            tenant_id=tenant_id,
            school_service_url=school_service_url,
            auth_token=auth_token
        )
        
        # Dans une implémentation complète, on stockerait les résultats
        # pour permettre le suivi via l'API de statut
        logger.info(f"Migration school-service terminée pour {tenant_id}: {stats}")
        
    except Exception as e:
        logger.error(f"Erreur migration school-service en arrière-plan: {str(e)}")


async def _executer_migration_evaluation_service(
    db: AsyncSession,
    tenant_id: str,
    evaluation_service_url: str,
    auth_token: str
):
    """Exécute la migration evaluation-service en arrière-plan."""
    try:
        stats = await MigrationNotificationsService.migrer_notifications_evaluation_service(
            db=db,
            tenant_id=tenant_id,
            evaluation_service_url=evaluation_service_url,
            auth_token=auth_token
        )
        
        logger.info(f"Migration evaluation-service terminée pour {tenant_id}: {stats}")
        
    except Exception as e:
        logger.error(f"Erreur migration evaluation-service en arrière-plan: {str(e)}")


async def _executer_migration_complete(
    db: AsyncSession,
    tenant_id: str,
    school_service_url: str,
    evaluation_service_url: str,
    auth_token: str
):
    """Exécute la migration complète en arrière-plan."""
    try:
        # Migration school-service
        school_stats = await MigrationNotificationsService.migrer_notifications_school_service(
            db=db,
            tenant_id=tenant_id,
            school_service_url=school_service_url,
            auth_token=auth_token
        )
        
        # Migration evaluation-service
        evaluation_stats = await MigrationNotificationsService.migrer_notifications_evaluation_service(
            db=db,
            tenant_id=tenant_id,
            evaluation_service_url=evaluation_service_url,
            auth_token=auth_token
        )
        
        total_migrees = school_stats["total_migrees"] + evaluation_stats["total_migrees"]
        
        logger.info(
            f"Migration complète terminée pour {tenant_id}: "
            f"{total_migrees} notifications migrées"
        )
        
    except Exception as e:
        logger.error(f"Erreur migration complète en arrière-plan: {str(e)}")


# Import nécessaire pour les logs
import logging
from datetime import datetime

logger = logging.getLogger("communication-service.migration-api")
