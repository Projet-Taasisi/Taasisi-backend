"""
API endpoints pour la gestion des notifications spécifiques
"""
from fastapi import APIRouter, Depends, status, Query, Path, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Dict, Any
import logging

from app.db.database import get_db
from app.models.communication import TypeNotification
from app.schemas.communication import (
    Notification as NotificationSchema,
    NotificationCreate,
    NotificationUpdate,
    NotificationDetail,
    NotificationList,
    NotificationBatchCreate
)
from app.utils.auth import verify_token, enseignant_or_higher
from app.utils.error_handling import handle_exceptions
from app.services.notification_service import NotificationService

# Configuration du logger
logger = logging.getLogger("communication-service.endpoints.notifications")


# Création du routeur
router = APIRouter()


@router.post("/", response_model=NotificationSchema, status_code=status.HTTP_201_CREATED)
@handle_exceptions
async def create_notification(
    notification: NotificationCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Crée une nouvelle notification.
    
    Tout enseignant ou administrateur peut créer une notification.
    
    Args:
        notification: Données de la notification à créer
        background_tasks: Tâches d'arrière-plan pour l'envoi asynchrone
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        La notification créée
        
    Raises:
        HTTPException 400: Si les données sont invalides
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'a pas les droits requis
        HTTPException 500: Si une erreur serveur survient
    """
    return await NotificationService.create_notification(
        db=db,
        notification=notification,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id") or notification.tenant_id,
        background_tasks=background_tasks
    )


@router.get("/", response_model=List[NotificationDetail])
@handle_exceptions
async def get_notifications(
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(50, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    type_notification: TypeNotification = Query(
        None, description="Type de notification à filtrer"
    ),
    est_lu: bool = Query(None, description="Filtre par statut de lecture"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Récupère les notifications de l'utilisateur.
    
    Args:
        skip: Nombre d'éléments à sauter
        limit: Nombre maximum d'éléments à retourner
        type_notification: Type de notification à filtrer
        est_lu: Filtre par statut de lecture
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Liste des notifications de l'utilisateur
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 500: Si une erreur serveur survient
    """
    return await NotificationService.get_user_notifications(
        db=db,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id"),
        skip=skip,
        limit=limit,
        type_notification=type_notification,
        est_lu=est_lu
    )


@router.get("/{notification_id}", response_model=NotificationDetail)
@handle_exceptions
async def get_notification(
    notification_id: int = Path(..., description="ID de la notification"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Récupère une notification spécifique.
    
    Args:
        notification_id: ID de la notification
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Détails de la notification
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'est pas le destinataire de la notification
        HTTPException 404: Si la notification n'existe pas
        HTTPException 500: Si une erreur serveur survient
    """
    return await NotificationService.get_notification_by_id(
        db=db,
        notification_id=notification_id,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id")
    )


@router.patch("/{notification_id}/read", response_model=NotificationDetail)
@handle_exceptions
async def mark_notification_as_read(
    notification_id: int = Path(..., description="ID de la notification"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Marque une notification comme lue.
    
    Args:
        notification_id: ID de la notification
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        La notification mise à jour
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'est pas le destinataire de la notification
        HTTPException 404: Si la notification n'existe pas
        HTTPException 500: Si une erreur serveur survient
    """
    return await NotificationService.mark_notification_as_read(
        db=db,
        notification_id=notification_id,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id")
    )


@router.post("/batch", response_model=Dict[str, Any], status_code=status.HTTP_202_ACCEPTED)
@handle_exceptions
@enseignant_or_higher
async def create_batch_notifications(
    batch: NotificationBatchCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Crée un lot de notifications en arrière-plan.
    
    Seul un enseignant ou un administrateur peut créer un lot de notifications.
    
    Args:
        batch: Données du lot de notifications à créer
        background_tasks: Tâches d'arrière-plan pour l'envoi asynchrone
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Message de confirmation et ID de job
        
    Raises:
        HTTPException 400: Si les données sont invalides
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'a pas les droits requis
        HTTPException 500: Si une erreur serveur survient
    """
    job_id = await NotificationService.create_batch_notifications(
        db=db,
        batch=batch,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id") or batch.tenant_id,
        background_tasks=background_tasks
    )
    
    return {
        "message": "Traitement du lot de notifications lancé en arrière-plan",
        "job_id": job_id
    }


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
@handle_exceptions
async def delete_notification(
    notification_id: int = Path(..., description="ID de la notification"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Supprime une notification.
    
    Un utilisateur ne peut supprimer que ses propres notifications.
    
    Args:
        notification_id: ID de la notification
        db: Session de base de données
        token: Token d'authentification
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'est pas le destinataire de la notification
        HTTPException 404: Si la notification n'existe pas
        HTTPException 500: Si une erreur serveur survient
    """
    await NotificationService.delete_notification(
        db=db,
        notification_id=notification_id,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id")
    )
    return None
