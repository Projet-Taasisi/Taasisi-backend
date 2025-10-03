"""
API endpoints pour la gestion des communications générales
"""
from fastapi import (
    APIRouter, Depends, HTTPException, status, Query, Path, 
    BackgroundTasks, UploadFile, File, Form, Body
)
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict, Any
import logging
from datetime import datetime

from app.db.database import get_db
from app.models.communication import (
    Communication, ReceptionCommunication, SignatureCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication
)
from app.schemas.communication import (
    Communication as CommunicationSchema,
    CommunicationCreate, CommunicationUpdate, CommunicationDetail,
    PieceJointe as PieceJointeSchema,
    ReceptionCommunication as ReceptionCommunicationSchema,
    ReceptionCommunicationCreate,
    SignatureCommunication as SignatureCommunicationSchema,
    SignatureCommunicationCreate
)
from app.utils.auth import verify_token, enseignant_or_higher, directeur_or_higher
from app.utils.error_handling import (
    handle_exceptions, AppException, NotFoundError, 
    ForbiddenError, ValidationError, DatabaseError
)
from app.services.communication_service import CommunicationService
from app.utils.cache import invalidate_cache_for_tenant
from app.utils.messaging import publish_message, publish_task

# Configuration du logger
logger = logging.getLogger("communication-service.endpoints.communications")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=CommunicationSchema, status_code=status.HTTP_201_CREATED)
async def create_communication(
    communication: CommunicationCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(enseignant_or_higher)
):
    """
    Crée une nouvelle communication
    Nécessite le rôle d'enseignant ou supérieur
    """
    try:
        # Récupération des informations utilisateur
        user_id = token.get("user_id")
        tenant_id = token.get("tenant_id")
        user_role = token.get("role")
        
        if not user_id or not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Informations d'authentification invalides"
            )
            
        # Utiliser le service pour créer la communication
        service = CommunicationService()
        communication_created = await service.create_communication(
            db=db,
            communication=communication,
            user_id=user_id,
            tenant_id=tenant_id,
            user_role=user_role
        )
        
        # Si la communication est à envoyer immédiatement, planifier l'envoi en tâche de fond
        if communication.statut == StatutCommunication.ENVOYE:
            background_tasks.add_task(
                service.send_communication,
                db=db,
                communication_id=communication_created.id,
                tenant_id=tenant_id
            )
        
        return communication_created
    except AppException as e:
        logger.error(f"Erreur d'application lors de la création de la communication: {e}")
        raise HTTPException(
            status_code=e.status_code,
            detail=e.detail
        )
    except Exception as e:
        logger.error(f"Erreur lors de la création d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur interne du serveur: {str(e)}"
        )


@router.get("/", response_model=List[CommunicationSchema])
async def get_communications(
    type_communication: Optional[TypeCommunication] = Query(None, description="Filtrer par type"),
    statut: Optional[StatutCommunication] = Query(None, description="Filtrer par statut"),
    priorite: Optional[PrioriteCommunication] = Query(None, description="Filtrer par priorité"),
    expediteur_id: Optional[int] = Query(None, description="Filtrer par expéditeur"),
    date_debut: Optional[datetime] = Query(None, description="Date de début pour filtrer"),
    date_fin: Optional[datetime] = Query(None, description="Date de fin pour filtrer"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Récupère la liste des communications
    Possibilité de filtrer par type, statut, priorité, expéditeur et dates
    """
    # Récupération des informations utilisateur
    user_id = token.get("user_id")
    tenant_id = token.get("tenant_id")
    user_role = token.get("role")
    
    if not user_id or not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Informations d'authentification invalides"
        )
    
    try:
        # Utiliser le service pour récupérer les communications
        service = CommunicationService()
        communications = await service.get_communications(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            user_role=user_role,
            statut=statut,
            type_communication=type_communication,
            priorite=priorite,
            expediteur_id=expediteur_id,
            date_debut=date_debut,
            date_fin=date_fin,
            skip=skip,
            limit=limit
        )
        
        return communications
    except AppException as e:
        logger.error(f"Erreur d'application lors de la récupération des communications: {e}")
        raise HTTPException(
            status_code=e.status_code,
            detail=e.detail
        )
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des communications: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération des communications"
        )


@router.get("/{communication_id}", response_model=CommunicationDetail)
async def get_communication(
    communication_id: int = Path(..., description="ID de la communication"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Récupère une communication par son ID avec les détails associés
    """
    # Récupération des informations utilisateur
    user_id = token.get("user_id")
    tenant_id = token.get("tenant_id")
    user_role = token.get("role")
    
    if not user_id or not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Informations d'authentification invalides"
        )
    
    try:
        # Utiliser le service pour récupérer la communication
        service = CommunicationService()
        communication = await service.get_communication_by_id(
            db=db,
            communication_id=communication_id,
            user_id=user_id,
            tenant_id=tenant_id,
            user_role=user_role
        )
        
        return communication
    except AppException as e:
        logger.error(f"Erreur d'application lors de la récupération de la communication: {e}")
        raise HTTPException(
            status_code=e.status_code,
            detail=e.detail
        )
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de la communication: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération de la communication"
        )


@router.put("/{communication_id}", response_model=CommunicationSchema)
async def update_communication(
    communication_id: int = Path(..., description="ID de la communication"),
    communication_update: CommunicationUpdate = Body(...),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(enseignant_or_higher)
):
    """
    Met à jour une communication existante
    Nécessite le rôle d'enseignant ou supérieur
    """
    # Récupération des informations utilisateur
    user_id = token.get("user_id")
    tenant_id = token.get("tenant_id")
    user_role = token.get("role")
    
    if not user_id or not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Informations d'authentification invalides"
        )
    
    try:
        # Utiliser le service pour mettre à jour la communication
        service = CommunicationService()
        updated_communication = await service.update_communication(
            db=db,
            communication_id=communication_id,
            communication_update=communication_update,
            user_id=user_id,
            tenant_id=tenant_id,
            user_role=user_role
        )
        
        # Si la communication est passée à l'état "envoyé", lancer l'envoi
        if (communication_update.statut == StatutCommunication.ENVOYE and 
            updated_communication.statut == StatutCommunication.ENVOYE and 
            updated_communication.date_envoi):
            # Planifier l'envoi en tâche de fond
            await service.send_communication(
                db=db,
                communication_id=communication_id,
                tenant_id=tenant_id
            )
        
        return updated_communication
    except AppException as e:
        logger.error(f"Erreur d'application lors de la mise à jour de la communication: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la mise à jour de la communication: {str(e)}"
        )


@router.post("/piece-jointe", response_model=PieceJointeSchema)
async def upload_piece_jointe(
    fichier: UploadFile = File(...),
    tenant_id: str = Form(...),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Télécharge une pièce jointe pour les communications
    """
    try:
        # Vérifier que le tenant_id correspond
        if token.get("tenant_id") != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès non autorisé à ce tenant"
            )
        
        # Utiliser le service pour télécharger la pièce jointe
        result = await CommunicationService.upload_piece_jointe(
            db=db,
            fichier=fichier,
            tenant_id=tenant_id
        )
        
        return result
    except ValidationError as e:
        logger.warning(f"Validation échouée: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e.message)
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors du téléchargement d'une pièce jointe: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors du téléchargement de la pièce jointe: {str(e)}"
        )


@router.post("/{communication_id}/envoyer")
async def envoyer_communication_endpoint(
    communication_id: int = Path(..., description="ID de la communication"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(enseignant_or_higher)
):
    """
    Envoie une communication existante aux destinataires
    Nécessite le rôle d'enseignant ou supérieur
    """
    try:
        # Utiliser le service pour envoyer la communication
        await CommunicationService.envoyer_communication(
            db=db,
            communication_id=communication_id,
            tenant_id=token.get("tenant_id")
        )
        
        # Récupérer les détails mis à jour
        result = await CommunicationService.get_communication(
            db=db,
            communication_id=communication_id,
            tenant_id=token.get("tenant_id")
        )
        
        return {
            "success": True, 
            "message": "Communication envoyée avec succès", 
            "details": result
        }
    except NotFoundError as e:
        logger.warning(f"Communication non trouvée: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Communication avec l'ID {communication_id} non trouvée"
        )
    except ForbiddenError as e:
        logger.warning(f"Accès non autorisé: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e.message)
        )
    except ValidationError as e:
        logger.warning(f"Validation échouée: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e.message)
        )
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de l'envoi de la communication: {str(e)}"
        )


@router.post("/signature", response_model=SignatureCommunicationSchema)
async def signer_communication(
    signature: SignatureCommunicationCreate,
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(verify_token)
):
    """
    Signe une communication par un parent
    """
    try:
        # Utiliser le service pour signer la communication
        result = await CommunicationService.signer_communication(
            db=db,
            signature=signature,
            user_id=token.get("user_id"),
            tenant_id=token.get("tenant_id")
        )
        
        return result
    except NotFoundError as e:
        logger.warning(f"Réception non trouvée: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Réception avec l'ID {signature.reception_id} non trouvée"
        )
    except ForbiddenError as e:
        logger.warning(f"Accès non autorisé: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e.message)
        )
    except ValidationError as e:
        logger.warning(f"Validation échouée: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e.message)
        )
    except Exception as e:
        logger.error(f"Erreur lors de la signature d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la signature de la communication: {str(e)}"
        )


@router.get("/receptions/{communication_id}", response_model=List[ReceptionCommunicationSchema])
async def get_receptions(
    communication_id: int,
    est_lu: Optional[bool] = None,
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_db),
    token: Dict[str, Any] = Depends(enseignant_or_higher)
):
    """
    Récupère la liste des réceptions pour une communication
    Nécessite le rôle d'enseignant ou supérieur
    """
    try:
        # Utiliser le service pour récupérer les réceptions
        receptions = await CommunicationService.get_receptions(
            db=db,
            communication_id=communication_id,
            tenant_id=token.get("tenant_id"),
            est_lu=est_lu,
            skip=skip,
            limit=limit
        )
        
        return receptions
    except NotFoundError as e:
        logger.warning(f"Communication non trouvée: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Communication avec l'ID {communication_id} non trouvée"
        )
    except DatabaseError as e:
        logger.error(f"Erreur de base de données: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération des réceptions"
        )


# Fonction auxiliaire pour envoyer une communication
async def envoyer_communication(communication_id: int, tenant_id: str, db: AsyncSession):
    """
    Fonction pour envoyer une communication aux destinataires
    Appelée en tâche de fond après la création ou la mise à jour d'une communication
    """
    try:
        # Utiliser le service pour envoyer la communication
        result = await CommunicationService.envoyer_communication(
            db=db,
            communication_id=communication_id,
            tenant_id=tenant_id
        )
        return result
    except NotFoundError as e:
        logger.error(f"Communication non trouvée: {str(e)}")
        return {"success": False, "error": "Communication non trouvée"}
    except ValidationError as e:
        logger.error(f"Erreur de validation: {str(e)}")
        return {"success": False, "error": str(e.message)}
    except DatabaseError as e:
    except Exception as e:
        logger.error(f"Erreur inattendue: {str(e)}")
        return {"success": False, "error": "Erreur inattendue lors de l'envoi de la communication"}
