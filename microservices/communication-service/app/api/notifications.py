"""
API endpoints pour la gestion des notifications spécifiques
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging
from datetime import datetime

from ..db.database import get_db
from ..models.communication import (
    Communication, Notification, ReceptionCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication, TypeNotification
)
from ..schemas.communication import (
    Notification as NotificationSchema,
    NotificationCreate,
    NotificationUpdate,
    NotificationDetail,
    NotificationBatchCreate,
    ReceptionCommunication as ReceptionCommunicationSchema
)
from ..utils.auth import verify_token, enseignant_or_higher, directeur_or_higher
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.messaging import publish_message, publish_task

# Configuration du logger
logger = logging.getLogger("communication-service.notifications")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=NotificationDetail, status_code=status.HTTP_201_CREATED)
async def create_notification(
    notification: NotificationCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée une nouvelle notification
    Nécessite le rôle d'enseignant ou supérieur
    """
    try:
        # Créer d'abord la communication associée
        db_communication = Communication(**notification.communication.dict(exclude={"destinataires", "pieces_jointes_ids"}))
        
        # Forcer le type à NOTIFICATION
        db_communication.type = TypeCommunication.NOTIFICATION
        
        # Si la notification est à envoyer immédiatement, définir la date d'envoi
        if db_communication.statut == StatutCommunication.ENVOYE:
            db_communication.date_envoi = datetime.now()
        
        db.add(db_communication)
        db.commit()
        db.refresh(db_communication)
        
        # Créer ensuite la notification
        db_notification = Notification(
            communication_id=db_communication.id,
            type_notification=notification.type_notification,
            source_id=notification.source_id,
            source_type=notification.source_type,
            data=notification.data,
            actions=notification.actions,
            est_automatique=notification.est_automatique,
            tenant_id=notification.tenant_id
        )
        
        db.add(db_notification)
        db.commit()
        db.refresh(db_notification)
        
        # Ajouter les pièces jointes si fournies
        if notification.communication.pieces_jointes_ids:
            # Ajouter les pièces jointes
            db.execute(
                "INSERT INTO pieces_jointes_communication (communication_id, piece_jointe_id) "
                "SELECT :comm_id, id FROM pieces_jointes WHERE id IN :piece_ids",
                {
                    "comm_id": db_communication.id, 
                    "piece_ids": tuple(notification.communication.pieces_jointes_ids)
                }
            )
            db.commit()
        
        # Ajouter les destinataires
        if notification.communication.destinataires:
            for dest in notification.communication.destinataires:
                db.execute(
                    "INSERT INTO destinataires_communication (communication_id, groupe_id, type_destinataire, tenant_id) "
                    "VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)",
                    {
                        "comm_id": db_communication.id,
                        "groupe_id": dest.groupe_id,
                        "type_dest": dest.type_destinataire,
                        "tenant_id": notification.tenant_id
                    }
                )
            db.commit()
        
        # Si la notification est à envoyer immédiatement, planifier l'envoi en tâche de fond
        if db_communication.statut == StatutCommunication.ENVOYE:
            background_tasks.add_task(
                envoyer_notification,
                db_notification.id,
                notification.tenant_id,
                db
            )
        
        # Récupérer les données complètes pour la réponse
        result = {
            **db_notification.__dict__,
            "communication": db_communication
        }
        
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création de la notification"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'une notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la notification"
        )

@router.post("/batch", status_code=status.HTTP_202_ACCEPTED)
async def create_notifications_batch(
    notifications_batch: NotificationBatchCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée plusieurs notifications en une seule requête
    Utile pour notifier plusieurs utilisateurs en même temps
    Nécessite le rôle d'enseignant ou supérieur
    """
    try:
        created_notifications = []
        
        # Pour chaque destinataire, créer une notification individuelle
        for destinataire in notifications_batch.destinataires:
            # Créer la communication
            db_communication = Communication(
                type=TypeCommunication.NOTIFICATION,
                titre=notifications_batch.titre,
                contenu=notifications_batch.contenu,
                expediteur_id=notifications_batch.expediteur_id,
                expediteur_type=notifications_batch.expediteur_type,
                priorite=notifications_batch.priorite,
                statut=StatutCommunication.ENVOYE,
                date_envoi=datetime.now(),
                tenant_id=notifications_batch.tenant_id
            )
            
            db.add(db_communication)
            db.commit()
            db.refresh(db_communication)
            
            # Créer la notification
            db_notification = Notification(
                communication_id=db_communication.id,
                type_notification=notifications_batch.type_notification,
                data=notifications_batch.data,
                actions=notifications_batch.actions,
                est_automatique=True,
                tenant_id=notifications_batch.tenant_id
            )
            
            db.add(db_notification)
            db.commit()
            db.refresh(db_notification)
            
            # Ajouter le destinataire
            db.execute(
                "INSERT INTO destinataires_communication (communication_id, groupe_id, type_destinataire, tenant_id) "
                "VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)",
                {
                    "comm_id": db_communication.id,
                    "groupe_id": destinataire.get("id"),
                    "type_dest": destinataire.get("type"),
                    "tenant_id": notifications_batch.tenant_id
                }
            )
            db.commit()
            
            created_notifications.append(db_notification.id)
        
        # Planifier l'envoi des notifications en tâche de fond
        background_tasks.add_task(
            envoyer_notifications_batch,
            created_notifications,
            notifications_batch.tenant_id,
            db
        )
        
        return {
            "status": "accepted",
            "message": f"{len(created_notifications)} notifications créées et en cours d'envoi",
            "notification_ids": created_notifications
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création en lot de notifications: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création en lot de notifications"
        )

@router.get("/", response_model=List[NotificationSchema])
@tenant_aware_cache(expire=300)
async def get_notifications(
    type_notification: Optional[TypeNotification] = Query(None, description="Filtrer par type de notification"),
    source_id: Optional[int] = Query(None, description="Filtrer par ID de la source"),
    source_type: Optional[str] = Query(None, description="Filtrer par type de la source"),
    expediteur_id: Optional[int] = Query(None, description="Filtrer par expéditeur"),
    est_automatique: Optional[bool] = Query(None, description="Filtrer par génération automatique"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des notifications
    Possibilité de filtrer par type, source, expéditeur et génération automatique
    """
    # Construire la requête de base avec jointure sur Communication
    query = db.query(Notification).join(
        Communication, Notification.communication_id == Communication.id
    )
    
    # Application des filtres
    if type_notification:
        query = query.filter(Notification.type_notification == type_notification)
    
    if source_id:
        query = query.filter(Notification.source_id == source_id)
    
    if source_type:
        query = query.filter(Notification.source_type == source_type)
    
    if expediteur_id:
        query = query.filter(Communication.expediteur_id == expediteur_id)
    
    if est_automatique is not None:
        query = query.filter(Notification.est_automatique == est_automatique)
    
    # Tri par date de création de la communication, les plus récentes d'abord
    query = query.order_by(Communication.date_creation.desc())
    
    # Pagination
    notifications = query.offset(skip).limit(limit).all()
    
    return notifications

@router.get("/{notification_id}", response_model=NotificationDetail)
@tenant_aware_cache(expire=300)
async def get_notification(
    notification_id: int = Path(..., description="ID de la notification"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une notification par son ID avec les détails associés
    """
    # Récupérer la notification
    notification = db.query(Notification).filter(Notification.id == notification_id).first()
    
    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification non trouvée"
        )
    
    # Récupérer la communication associée
    communication = db.query(Communication).filter(Communication.id == notification.communication_id).first()
    
    if not communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Récupérer les pièces jointes
    pieces_jointes_query = db.execute(
        "SELECT p.* FROM pieces_jointes p "
        "JOIN pieces_jointes_communication pc ON p.id = pc.piece_jointe_id "
        "WHERE pc.communication_id = :comm_id",
        {"comm_id": communication.id}
    )
    pieces_jointes = [dict(row) for row in pieces_jointes_query]
    
    # Récupérer les destinataires
    destinataires_query = db.execute(
        "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
        {"comm_id": communication.id}
    )
    destinataires = [dict(row) for row in destinataires_query]
    
    # Construire la réponse détaillée
    communication_detail = {
        **communication.__dict__,
        "pieces_jointes": pieces_jointes,
        "destinataires": destinataires
    }
    
    result = {
        **notification.__dict__,
        "communication": communication_detail
    }
    
    return result

@router.put("/{notification_id}", response_model=NotificationSchema)
async def update_notification(
    notification_id: int = Path(..., description="ID de la notification"),
    notification_update: NotificationUpdate = Depends(),
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Met à jour une notification existante
    Nécessite le rôle d'enseignant ou supérieur
    """
    db_notification = db.query(Notification).filter(Notification.id == notification_id).first()
    
    if not db_notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification non trouvée"
        )
    
    # Récupérer la communication associée
    db_communication = db.query(Communication).filter(Communication.id == db_notification.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que l'utilisateur est l'expéditeur ou a un rôle de direction
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_communication.expediteur_id != user_id and 
        not any(role in ["directeur_discipline", "directeur_etudes", "prefet", "secretaire", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de modifier cette notification"
        )
    
    # Mise à jour des champs
    update_data = notification_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_notification, key, value)
    
    try:
        db.commit()
        db.refresh(db_notification)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_notification.tenant_id, f"notifications*")
        
        return db_notification
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de la notification"
        )

@router.post("/envoyer/{notification_id}", status_code=status.HTTP_202_ACCEPTED)
async def envoyer_notification_endpoint(
    notification_id: int = Path(..., description="ID de la notification"),
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Envoie une notification existante aux destinataires
    Nécessite le rôle d'enseignant ou supérieur
    """
    db_notification = db.query(Notification).filter(Notification.id == notification_id).first()
    
    if not db_notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification non trouvée"
        )
    
    # Récupérer la communication associée
    db_communication = db.query(Communication).filter(Communication.id == db_notification.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que la notification n'a pas déjà été envoyée
    if db_communication.statut == StatutCommunication.ENVOYE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette notification a déjà été envoyée"
        )
    
    # Mettre à jour le statut et la date d'envoi
    db_communication.statut = StatutCommunication.ENVOYE
    db_communication.date_envoi = datetime.now()
    
    try:
        db.commit()
        
        # Publier un message pour envoyer la notification
        await publish_message(
            "notification.envoyer",
            {
                "notification_id": db_notification.id,
                "communication_id": db_communication.id,
                "type": db_notification.type_notification.value,
                "expediteur_id": db_communication.expediteur_id,
                "titre": db_communication.titre
            },
            db_notification.tenant_id
        )
        
        return {
            "status": "accepted",
            "message": "Envoi de la notification en cours",
            "notification_id": notification_id
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi d'une notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de l'envoi de la notification"
        )

@router.get("/utilisateur/{utilisateur_id}", response_model=List[NotificationDetail])
@tenant_aware_cache(expire=300)
async def get_notifications_utilisateur(
    utilisateur_id: int = Path(..., description="ID de l'utilisateur"),
    est_lu: Optional[bool] = Query(None, description="Filtrer par statut de lecture"),
    type_notification: Optional[TypeNotification] = Query(None, description="Filtrer par type de notification"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les notifications pour un utilisateur spécifique
    """
    # Vérifier que l'utilisateur est bien celui qui demande ses notifications ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (user_id != utilisateur_id and 
        not any(role in ["directeur_discipline", "directeur_etudes", "prefet", "secretaire", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de voir les notifications de cet utilisateur"
        )
    
    # Construire la requête
    query = db.query(Notification).join(
        Communication, Notification.communication_id == Communication.id
    ).join(
        ReceptionCommunication, 
        (ReceptionCommunication.communication_id == Communication.id) & 
        (ReceptionCommunication.destinataire_id == utilisateur_id)
    )
    
    # Filtrer par statut de lecture si spécifié
    if est_lu is not None:
        query = query.filter(ReceptionCommunication.est_lu == est_lu)
    
    # Filtrer par type de notification si spécifié
    if type_notification:
        query = query.filter(Notification.type_notification == type_notification)
    
    # Tri par date d'envoi
    query = query.order_by(Communication.date_envoi.desc())
    
    # Pagination
    notifications = query.offset(skip).limit(limit).all()
    
    # Construire la réponse détaillée pour chaque notification
    results = []
    for notification in notifications:
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == notification.communication_id).first()
        
        # Récupérer la réception associée
        reception = db.query(ReceptionCommunication).filter(
            (ReceptionCommunication.communication_id == communication.id) & 
            (ReceptionCommunication.destinataire_id == utilisateur_id)
        ).first()
        
        # Récupérer les pièces jointes
        pieces_jointes_query = db.execute(
            "SELECT p.* FROM pieces_jointes p "
            "JOIN pieces_jointes_communication pc ON p.id = pc.piece_jointe_id "
            "WHERE pc.communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        pieces_jointes = [dict(row) for row in pieces_jointes_query]
        
        # Construire la réponse
        communication_detail = {
            **communication.__dict__,
            "pieces_jointes": pieces_jointes,
            "reception": reception.__dict__ if reception else None
        }
        
        result = {
            **notification.__dict__,
            "communication": communication_detail
        }
        
        results.append(result)
    
    return results

# Fonction auxiliaire pour envoyer une notification
async def envoyer_notification(notification_id: int, tenant_id: str, db: Session):
    """
    Fonction pour envoyer une notification aux destinataires
    Appelée en tâche de fond après la création ou la mise à jour d'une notification
    """
    try:
        # Récupérer la notification
        notification = db.query(Notification).filter(Notification.id == notification_id).first()
        
        if not notification:
            logger.error(f"Notification {notification_id} non trouvée lors de l'envoi")
            return
        
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == notification.communication_id).first()
        
        if not communication:
            logger.error(f"Communication {notification.communication_id} non trouvée lors de l'envoi de la notification {notification_id}")
            return
        
        # Récupérer les destinataires
        destinataires_query = db.execute(
            "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        destinataires = [dict(row) for row in destinataires_query]
        
        if not destinataires:
            logger.warning(f"Aucun destinataire trouvé pour la notification {notification_id}")
            return
        
        # Pour chaque destinataire, récupérer les utilisateurs correspondants
        # Dans un système réel, cela impliquerait des appels au service des utilisateurs
        
        # Simuler les ID utilisateurs pour cet exemple
        utilisateurs = []
        for dest in destinataires:
            if dest["type_destinataire"] == "classe":
                # Simuler les élèves et parents d'une classe
                eleves_ids = [1001, 1002, 1003]  # Exemple d'IDs d'élèves
                parents_ids = [2001, 2002, 2003]  # Exemple d'IDs de parents
                
                utilisateurs.extend([
                    {"id": eleve_id, "type": "eleve"} for eleve_id in eleves_ids
                ])
                utilisateurs.extend([
                    {"id": parent_id, "type": "parent"} for parent_id in parents_ids
                ])
            
            elif dest["type_destinataire"] == "eleve":
                utilisateurs.append({"id": dest["groupe_id"], "type": "eleve"})
            
            elif dest["type_destinataire"] == "parent":
                utilisateurs.append({"id": dest["groupe_id"], "type": "parent"})
            
            elif dest["type_destinataire"] == "enseignant":
                utilisateurs.append({"id": dest["groupe_id"], "type": "enseignant"})
        
        # Créer les enregistrements de réception
        for user in utilisateurs:
            # Déterminer le canal d'envoi en fonction du type de notification et des préférences utilisateur
            # Dans un système réel, cela dépendrait des préférences de l'utilisateur
            canal = "app"  # Par défaut, envoi dans l'application
            
            # Pour certains types de notification, on pourrait également envoyer par email ou SMS
            if notification.type_notification in [TypeNotification.ABSENCE, TypeNotification.RETARD]:
                canal = "email,sms,app"  # Envoi par plusieurs canaux pour les notifications importantes
            
            # Créer l'enregistrement de réception
            reception = ReceptionCommunication(
                communication_id=communication.id,
                destinataire_id=user["id"],
                destinataire_type=user["type"],
                canal_envoi=canal,
                tenant_id=tenant_id
            )
            
            db.add(reception)
        
        db.commit()
        
        # Publier un message pour confirmer l'envoi
        await publish_message(
            "notification.envoyee",
            {
                "notification_id": notification.id,
                "communication_id": communication.id,
                "type": notification.type_notification.value,
                "titre": communication.titre,
                "nb_destinataires": len(utilisateurs)
            },
            tenant_id
        )
        
        logger.info(f"Notification {notification_id} envoyée à {len(utilisateurs)} destinataires")
    
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi de la notification {notification_id}: {str(e)}")

# Fonction auxiliaire pour envoyer plusieurs notifications
async def envoyer_notifications_batch(notification_ids: List[int], tenant_id: str, db: Session):
    """
    Fonction pour envoyer plusieurs notifications en lot
    """
    for notification_id in notification_ids:
        await envoyer_notification(notification_id, tenant_id, db)
