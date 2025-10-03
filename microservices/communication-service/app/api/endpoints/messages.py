"""
API endpoints pour la gestion des messages directs entre utilisateurs
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
import logging

from app.db.database import get_db
from app.schemas.communication import (
    MessageDirect as MessageDirectSchema,
    MessageDirectCreate,
    MessageDirectDetail,
    MessageDirectList,
    ConversationDetail
)
from app.utils.auth import verify_token
from app.utils.error_handling import (
    AppException, convert_exception_to_http_exception, handle_exceptions
)
from app.services.message_service import MessageService

# Configuration du logger
logger = logging.getLogger("communication-service.endpoints.messages")


# Création du routeur
router = APIRouter()


@router.post("/", response_model=MessageDirectSchema, status_code=status.HTTP_201_CREATED)
@handle_exceptions
async def create_message(
    message: MessageDirectCreate,
    db: AsyncSession = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Crée un nouveau message direct.
    
    Tout utilisateur authentifié peut envoyer un message.
    
    Args:
        message: Données du message à créer
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Le message créé
        
    Raises:
        HTTPException 400: Si les données sont invalides
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 500: Si une erreur serveur survient
    """
    return await MessageService.create_message(
        db=db,
        message=message,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id") or message.tenant_id
    )


@router.get("/conversations", response_model=List[ConversationDetail])
@handle_exceptions
async def get_conversations(
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(20, ge=1, le=50, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des conversations de l'utilisateur.
    
    Args:
        skip: Nombre d'éléments à sauter
        limit: Nombre maximum d'éléments à retourner
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Liste des conversations
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 500: Si une erreur serveur survient
    """
    return await MessageService.get_user_conversations(
        db=db,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id"),
        skip=skip,
        limit=limit
    )


@router.get("/conversations/{conversation_id}", response_model=List[MessageDirectDetail])
@handle_exceptions
async def get_conversation_messages(
    conversation_id: str = Path(..., description="ID de la conversation"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(50, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les messages d'une conversation.
    
    Args:
        conversation_id: ID de la conversation
        skip: Nombre d'éléments à sauter
        limit: Nombre maximum d'éléments à retourner
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Liste des messages de la conversation
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'est pas membre de la conversation
        HTTPException 500: Si une erreur serveur survient
    """
    return await MessageService.get_messages_by_conversation(
        db=db,
        conversation_id=conversation_id,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id"),
        skip=skip,
        limit=limit
    )


@router.post("/conversations/{conversation_id}/read", status_code=status.HTTP_200_OK)
@handle_exceptions
async def mark_conversation_as_read(
    conversation_id: str = Path(..., description="ID de la conversation"),
    db: AsyncSession = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Marque tous les messages d'une conversation comme lus.
    
    Args:
        conversation_id: ID de la conversation
        db: Session de base de données
        token: Token d'authentification
        
    Returns:
        Nombre de messages marqués comme lus
        
    Raises:
        HTTPException 401: Si l'utilisateur n'est pas authentifié
        HTTPException 403: Si l'utilisateur n'est pas membre de la conversation
        HTTPException 500: Si une erreur serveur survient
    """
    count = await MessageService.mark_messages_as_read(
        db=db,
        conversation_id=conversation_id,
        user_id=token.get("user_id"),
        tenant_id=token.get("tenant_id")
    )
    
    return {"message": f"{count} messages marqués comme lus"}
