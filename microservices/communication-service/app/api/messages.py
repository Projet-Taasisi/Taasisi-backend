"""
API endpoints pour la gestion des messages directs entre utilisateurs
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging
from datetime import datetime

from ..db.database import get_db
from ..models.communication import (
    Communication, MessageDirect, ReceptionCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication
)
from ..schemas.communication import (
    MessageDirect as MessageDirectSchema,
    MessageDirectCreate,
    MessageDirectUpdate,
    MessageDirectDetail,
    MessageDirectList
)
from ..utils.auth import verify_token, enseignant_or_higher
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.messaging import publish_message

# Configuration du logger
logger = logging.getLogger("communication-service.messages")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=MessageDirectDetail, status_code=status.HTTP_201_CREATED)
async def create_message(
    message: MessageDirectCreate,
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Crée un nouveau message direct
    Tout utilisateur authentifié peut envoyer un message
    """
    try:
        # Vérifier que l'expéditeur correspond à l'utilisateur authentifié
        user_id = token.get("user_id")
        if message.communication.expediteur_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Vous ne pouvez pas envoyer un message au nom de quelqu'un d'autre"
            )
        
        # Créer d'abord la communication associée
        db_communication = Communication(**message.communication.dict(exclude={"destinataires", "pieces_jointes_ids"}))
        
        # Forcer le type à MESSAGE_DIRECT
        db_communication.type = TypeCommunication.MESSAGE_DIRECT
        
        # Un message direct est envoyé immédiatement
        db_communication.statut = StatutCommunication.ENVOYE
        db_communication.date_envoi = datetime.now()
        
        db.add(db_communication)
        db.commit()
        db.refresh(db_communication)
        
        # Créer ensuite le message
        db_message = MessageDirect(
            communication_id=db_communication.id,
            conversation_id=message.conversation_id,
            parent_id=message.parent_id,
            est_lu=False,
            tenant_id=message.tenant_id
        )
        
        db.add(db_message)
        db.commit()
        db.refresh(db_message)
        
        # Ajouter les pièces jointes si fournies
        if message.communication.pieces_jointes_ids:
            # Ajouter les pièces jointes
            db.execute(
                "INSERT INTO pieces_jointes_communication (communication_id, piece_jointe_id) "
                "SELECT :comm_id, id FROM pieces_jointes WHERE id IN :piece_ids",
                {
                    "comm_id": db_communication.id, 
                    "piece_ids": tuple(message.communication.pieces_jointes_ids)
                }
            )
            db.commit()
        
        # Ajouter les destinataires
        if message.communication.destinataires:
            for dest in message.communication.destinataires:
                db.execute(
                    "INSERT INTO destinataires_communication (communication_id, groupe_id, type_destinataire, tenant_id) "
                    "VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)",
                    {
                        "comm_id": db_communication.id,
                        "groupe_id": dest.groupe_id,
                        "type_dest": dest.type_destinataire,
                        "tenant_id": message.tenant_id
                    }
                )
                
                # Créer l'enregistrement de réception pour chaque destinataire
                db.execute(
                    "INSERT INTO receptions_communication (communication_id, destinataire_id, destinataire_type, canal_envoi, tenant_id) "
                    "VALUES (:comm_id, :dest_id, :dest_type, 'app,email', :tenant_id)",
                    {
                        "comm_id": db_communication.id,
                        "dest_id": dest.groupe_id,
                        "dest_type": dest.type_destinataire,
                        "tenant_id": message.tenant_id
                    }
                )
            
            db.commit()
        
        # Publier un message pour notifier le destinataire
        for dest in message.communication.destinataires:
            await publish_message(
                "message.envoye",
                {
                    "message_id": db_message.id,
                    "communication_id": db_communication.id,
                    "expediteur_id": db_communication.expediteur_id,
                    "expediteur_type": db_communication.expediteur_type,
                    "destinataire_id": dest.groupe_id,
                    "destinataire_type": dest.type_destinataire,
                    "titre": db_communication.titre,
                    "contenu_preview": db_communication.contenu[:100] if db_communication.contenu else ""
                },
                message.tenant_id
            )
        
        # Récupérer les données complètes pour la réponse
        result = {
            **db_message.__dict__,
            "communication": db_communication.__dict__
        }
        
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création du message"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'un message: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création du message"
        )

@router.get("/conversation/{conversation_id}", response_model=MessageDirectList)
@tenant_aware_cache(expire=60)
async def get_messages_conversation(
    conversation_id: str = Path(..., description="ID de la conversation"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(50, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les messages d'une conversation
    """
    # Vérifier que l'utilisateur a accès à cette conversation
    user_id = token.get("user_id")
    user_type = token.get("user_type", "")
    
    # Dans un système réel, il faudrait vérifier si l'utilisateur est membre de la conversation
    # Pour ce prototype, on suppose qu'il a accès si la conversation existe
    
    # Construire la requête pour récupérer les messages
    query = db.query(MessageDirect).join(
        Communication, MessageDirect.communication_id == Communication.id
    ).filter(
        MessageDirect.conversation_id == conversation_id
    ).order_by(
        Communication.date_creation.desc()
    )
    
    # Compter le nombre total de messages
    total_messages = query.count()
    
    # Appliquer la pagination
    messages = query.offset(skip).limit(limit).all()
    
    # Récupérer les détails pour chaque message
    results = []
    for message in messages:
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == message.communication_id).first()
        
        # Récupérer les pièces jointes
        pieces_jointes_query = db.execute(
            "SELECT p.* FROM pieces_jointes p "
            "JOIN pieces_jointes_communication pc ON p.id = pc.piece_jointe_id "
            "WHERE pc.communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        pieces_jointes = [dict(row) for row in pieces_jointes_query]
        
        # Vérifier si l'utilisateur est l'expéditeur
        est_expediteur = communication.expediteur_id == user_id and communication.expediteur_type == user_type
        
        # Récupérer le statut de lecture
        if est_expediteur:
            # Si l'utilisateur est l'expéditeur, vérifier si le destinataire a lu le message
            reception = db.query(ReceptionCommunication).filter(
                ReceptionCommunication.communication_id == communication.id,
                ReceptionCommunication.destinataire_id != user_id
            ).first()
        else:
            # Si l'utilisateur est le destinataire, vérifier son propre statut de lecture
            reception = db.query(ReceptionCommunication).filter(
                ReceptionCommunication.communication_id == communication.id,
                ReceptionCommunication.destinataire_id == user_id
            ).first()
        
        est_lu = reception.est_lu if reception else False
        
        # Construire la réponse détaillée
        communication_detail = {
            **communication.__dict__,
            "pieces_jointes": pieces_jointes
        }
        
        result = {
            **message.__dict__,
            "communication": communication_detail,
            "est_expediteur": est_expediteur,
            "est_lu": est_lu
        }
        
        results.append(result)
    
    # Construire la réponse avec pagination
    response = {
        "messages": results,
        "total": total_messages,
        "conversation_id": conversation_id,
        "non_lus": sum(1 for m in results if not m["est_lu"] and not m["est_expediteur"])
    }
    
    return response

@router.get("/utilisateur", response_model=List[Dict[str, Any]])
@tenant_aware_cache(expire=300)
async def get_conversations_utilisateur(
    non_lus_seulement: bool = Query(False, description="Si vrai, renvoie seulement les conversations avec des messages non lus"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les conversations d'un utilisateur
    """
    user_id = token.get("user_id")
    user_type = token.get("user_type", "")
    
    # Construire la requête pour récupérer les conversations
    # Dans un système réel, cela impliquerait des jointures plus complexes
    
    # Récupérer les messages envoyés par l'utilisateur
    messages_envoyes = db.query(MessageDirect).join(
        Communication, MessageDirect.communication_id == Communication.id
    ).filter(
        Communication.expediteur_id == user_id,
        Communication.expediteur_type == user_type
    ).all()
    
    # Récupérer les messages reçus par l'utilisateur
    messages_recus = db.query(MessageDirect).join(
        Communication, MessageDirect.communication_id == Communication.id
    ).join(
        "destinataires_communication",
        Communication.id == "destinataires_communication.communication_id"
    ).filter(
        "destinataires_communication.groupe_id" == user_id,
        "destinataires_communication.type_destinataire" == user_type
    ).all()
    
    # Combiner et regrouper par conversation
    conversations = {}
    
    # Traiter les messages envoyés
    for message in messages_envoyes:
        if message.conversation_id not in conversations:
            conversations[message.conversation_id] = {
                "id": message.conversation_id,
                "dernier_message": None,
                "date_dernier_message": None,
                "non_lus": 0,
                "total_messages": 0,
                "participants": []
            }
        
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == message.communication_id).first()
        
        # Mettre à jour les informations de la conversation
        if not conversations[message.conversation_id]["date_dernier_message"] or communication.date_creation > conversations[message.conversation_id]["date_dernier_message"]:
            conversations[message.conversation_id]["dernier_message"] = {
                "id": message.id,
                "communication_id": message.communication_id,
                "titre": communication.titre,
                "contenu": communication.contenu,
                "date_creation": communication.date_creation,
                "expediteur_id": communication.expediteur_id,
                "expediteur_type": communication.expediteur_type
            }
            conversations[message.conversation_id]["date_dernier_message"] = communication.date_creation
        
        conversations[message.conversation_id]["total_messages"] += 1
        
        # Récupérer les destinataires
        destinataires_query = db.execute(
            "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        destinataires = [dict(row) for row in destinataires_query]
        
        # Ajouter les participants s'ils ne sont pas déjà présents
        for dest in destinataires:
            participant = {
                "id": dest["groupe_id"],
                "type": dest["type_destinataire"]
            }
            if participant not in conversations[message.conversation_id]["participants"]:
                conversations[message.conversation_id]["participants"].append(participant)
    
    # Traiter les messages reçus
    for message in messages_recus:
        if message.conversation_id not in conversations:
            conversations[message.conversation_id] = {
                "id": message.conversation_id,
                "dernier_message": None,
                "date_dernier_message": None,
                "non_lus": 0,
                "total_messages": 0,
                "participants": []
            }
        
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == message.communication_id).first()
        
        # Mettre à jour les informations de la conversation
        if not conversations[message.conversation_id]["date_dernier_message"] or communication.date_creation > conversations[message.conversation_id]["date_dernier_message"]:
            conversations[message.conversation_id]["dernier_message"] = {
                "id": message.id,
                "communication_id": message.communication_id,
                "titre": communication.titre,
                "contenu": communication.contenu,
                "date_creation": communication.date_creation,
                "expediteur_id": communication.expediteur_id,
                "expediteur_type": communication.expediteur_type
            }
            conversations[message.conversation_id]["date_dernier_message"] = communication.date_creation
        
        conversations[message.conversation_id]["total_messages"] += 1
        
        # Vérifier si le message est lu
        reception = db.query(ReceptionCommunication).filter(
            ReceptionCommunication.communication_id == message.communication_id,
            ReceptionCommunication.destinataire_id == user_id
        ).first()
        
        if reception and not reception.est_lu:
            conversations[message.conversation_id]["non_lus"] += 1
        
        # Ajouter l'expéditeur s'il n'est pas déjà présent
        participant = {
            "id": communication.expediteur_id,
            "type": communication.expediteur_type
        }
        if participant not in conversations[message.conversation_id]["participants"]:
            conversations[message.conversation_id]["participants"].append(participant)
    
    # Convertir en liste et filtrer si nécessaire
    results = list(conversations.values())
    
    if non_lus_seulement:
        results = [conv for conv in results if conv["non_lus"] > 0]
    
    # Trier par date du dernier message, du plus récent au plus ancien
    results.sort(key=lambda x: x["date_dernier_message"] if x["date_dernier_message"] else datetime.min, reverse=True)
    
    return results

@router.put("/marquer-lu/{message_id}", status_code=status.HTTP_200_OK)
async def marquer_message_lu(
    message_id: int = Path(..., description="ID du message"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Marque un message comme lu par l'utilisateur
    """
    user_id = token.get("user_id")
    
    # Récupérer le message
    message = db.query(MessageDirect).filter(MessageDirect.id == message_id).first()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message non trouvé"
        )
    
    # Récupérer la communication associée
    communication = db.query(Communication).filter(Communication.id == message.communication_id).first()
    
    if not communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que l'utilisateur est bien le destinataire
    reception = db.query(ReceptionCommunication).filter(
        ReceptionCommunication.communication_id == communication.id,
        ReceptionCommunication.destinataire_id == user_id
    ).first()
    
    if not reception:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'êtes pas le destinataire de ce message"
        )
    
    # Mettre à jour le statut de lecture
    reception.est_lu = True
    reception.date_lecture = datetime.now()
    
    try:
        db.commit()
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(message.tenant_id, f"messages*")
        
        return {"message": "Message marqué comme lu"}
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors du marquage du message comme lu: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du marquage du message comme lu"
        )

@router.put("/marquer-conversation-lue/{conversation_id}", status_code=status.HTTP_200_OK)
async def marquer_conversation_lue(
    conversation_id: str = Path(..., description="ID de la conversation"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Marque tous les messages d'une conversation comme lus par l'utilisateur
    """
    user_id = token.get("user_id")
    
    # Récupérer tous les messages de la conversation
    messages = db.query(MessageDirect).filter(
        MessageDirect.conversation_id == conversation_id
    ).all()
    
    if not messages:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation non trouvée ou vide"
        )
    
    # Pour chaque message, mettre à jour le statut de lecture
    for message in messages:
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == message.communication_id).first()
        
        if not communication:
            continue
        
        # Vérifier que l'utilisateur est bien le destinataire
        reception = db.query(ReceptionCommunication).filter(
            ReceptionCommunication.communication_id == communication.id,
            ReceptionCommunication.destinataire_id == user_id
        ).first()
        
        if not reception:
            continue
        
        # Mettre à jour le statut de lecture
        reception.est_lu = True
        reception.date_lecture = datetime.now()
    
    try:
        db.commit()
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(messages[0].tenant_id if messages else "", f"messages*")
        
        return {"message": "Tous les messages de la conversation marqués comme lus"}
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors du marquage des messages comme lus: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du marquage des messages comme lus"
        )

@router.post("/nouvelle-conversation", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def creer_nouvelle_conversation(
    participants: List[Dict[str, Any]],
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Crée une nouvelle conversation entre l'utilisateur et les participants spécifiés
    """
    user_id = token.get("user_id")
    user_type = token.get("user_type", "")
    
    # Vérifier qu'il y a au moins un participant
    if not participants:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Il faut au moins un participant pour créer une conversation"
        )
    
    # Générer un ID de conversation unique
    # Dans un système réel, il faudrait utiliser un générateur d'ID plus robuste
    import uuid
    conversation_id = str(uuid.uuid4())
    
    # Créer une conversation vide (sans message)
    # Dans un système réel, on pourrait stocker des métadonnées sur la conversation
    
    return {
        "id": conversation_id,
        "participants": [{"id": user_id, "type": user_type}, *participants],
        "date_creation": datetime.now(),
        "message": "Conversation créée avec succès"
    }

@router.get("/{message_id}", response_model=MessageDirectDetail)
@tenant_aware_cache(expire=300)
async def get_message(
    message_id: int = Path(..., description="ID du message"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère un message par son ID avec les détails associés
    """
    # Récupérer le message
    message = db.query(MessageDirect).filter(MessageDirect.id == message_id).first()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message non trouvé"
        )
    
    # Récupérer la communication associée
    communication = db.query(Communication).filter(Communication.id == message.communication_id).first()
    
    if not communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que l'utilisateur a accès à ce message
    user_id = token.get("user_id")
    user_type = token.get("user_type", "")
    
    # L'utilisateur peut accéder au message s'il est l'expéditeur ou le destinataire
    est_expediteur = communication.expediteur_id == user_id and communication.expediteur_type == user_type
    
    if not est_expediteur:
        # Vérifier si l'utilisateur est destinataire
        destinataire = db.execute(
            "SELECT * FROM destinataires_communication "
            "WHERE communication_id = :comm_id AND groupe_id = :user_id AND type_destinataire = :user_type",
            {
                "comm_id": communication.id,
                "user_id": user_id,
                "user_type": user_type
            }
        ).first()
        
        if not destinataire:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Vous n'avez pas accès à ce message"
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
        **message.__dict__,
        "communication": communication_detail,
        "est_expediteur": est_expediteur
    }
    
    return result
