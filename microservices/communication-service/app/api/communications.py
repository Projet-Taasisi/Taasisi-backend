"""
API endpoints pour la gestion des communications générales
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, BackgroundTasks, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging
import json
from datetime import datetime

from ..db.database import get_db
# Import des modèles existants dans communication.py
from ..models.communication import (
    Notification, TemplateNotification, HistoriqueNotification,
    TypeNotification, StatutNotification, PrioriteNotification, CanalCommunication
)
# Import des schémas existants pour les notifications consolidées
from ..schemas.notifications import (
    NotificationConsolidee,
    NotificationConsolideeCreate, NotificationConsolideeUpdate,
    NotificationConsolideeList, NotificationConsolideeDetail
)
from ..utils.auth import verify_token, enseignant_or_higher, directeur_or_higher
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.messaging import publish_message, publish_task

# Configuration du logger
logger = logging.getLogger("communication-service.communications")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=CommunicationSchema, status_code=status.HTTP_201_CREATED)
async def create_communication(
    communication: CommunicationCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée une nouvelle communication
    Nécessite le rôle d'enseignant ou supérieur
    """
    try:
        # Créer la communication de base
        db_communication = Communication(**{k: v for k, v in communication.dict().items() 
                                          if k not in ["destinataires", "pieces_jointes_ids"]})
        
        # Si la communication est programmée pour envoi immédiat, définir la date d'envoi
        if communication.statut == StatutCommunication.ENVOYE:
            db_communication.date_envoi = datetime.now()
        
        db.add(db_communication)
        db.commit()
        db.refresh(db_communication)
        
        # Ajouter les pièces jointes si fournies
        if communication.pieces_jointes_ids:
            pieces_jointes = db.query(PieceJointe).filter(
                PieceJointe.id.in_(communication.pieces_jointes_ids)
            ).all()
            
            db_communication.pieces_jointes = pieces_jointes
            db.commit()
        
        # Créer les entrées de destinataire
        if communication.destinataires:
            for dest in communication.destinataires:
                # Utiliser directement la table d'association
                db.execute(
                    "INSERT INTO destinataires_communication (communication_id, groupe_id, type_destinataire, tenant_id) "
                    "VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)",
                    {
                        "comm_id": db_communication.id,
                        "groupe_id": dest.groupe_id,
                        "type_dest": dest.type_destinataire,
                        "tenant_id": communication.tenant_id
                    }
                )
            
            db.commit()
        
        # Si la communication est à envoyer immédiatement, planifier l'envoi en tâche de fond
        if communication.statut == StatutCommunication.ENVOYE:
            background_tasks.add_task(
                envoyer_communication,
                db_communication.id,
                communication.tenant_id,
                db
            )
        
        return db_communication
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création de la communication"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la communication"
        )

@router.get("/", response_model=List[CommunicationSchema])
@tenant_aware_cache(expire=300)
async def get_communications(
    type_communication: Optional[TypeCommunication] = Query(None, description="Filtrer par type"),
    statut: Optional[StatutCommunication] = Query(None, description="Filtrer par statut"),
    priorite: Optional[PrioriteCommunication] = Query(None, description="Filtrer par priorité"),
    expediteur_id: Optional[int] = Query(None, description="Filtrer par expéditeur"),
    date_debut: Optional[datetime] = Query(None, description="Date de début pour filtrer"),
    date_fin: Optional[datetime] = Query(None, description="Date de fin pour filtrer"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des communications
    Possibilité de filtrer par type, statut, priorité, expéditeur et dates
    """
    query = db.query(Communication)
    
    # Application des filtres
    if type_communication:
        query = query.filter(Communication.type == type_communication)
    
    if statut:
        query = query.filter(Communication.statut == statut)
    
    if priorite:
        query = query.filter(Communication.priorite == priorite)
    
    if expediteur_id:
        query = query.filter(Communication.expediteur_id == expediteur_id)
    
    if date_debut:
        query = query.filter(Communication.date_creation >= date_debut)
    
    if date_fin:
        query = query.filter(Communication.date_creation <= date_fin)
    
    # Tri par date de création, les plus récentes d'abord
    query = query.order_by(Communication.date_creation.desc())
    
    # Pagination
    communications = query.offset(skip).limit(limit).all()
    
    return communications

@router.get("/{communication_id}", response_model=CommunicationDetail)
@tenant_aware_cache(expire=300)
async def get_communication(
    communication_id: int = Path(..., description="ID de la communication"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une communication par son ID avec les détails associés
    """
    # Récupérer la communication
    communication = db.query(Communication).filter(Communication.id == communication_id).first()
    
    if not communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication non trouvée"
        )
    
    # Récupérer les pièces jointes
    pieces_jointes = communication.pieces_jointes
    
    # Récupérer les destinataires
    destinataires_query = db.execute(
        "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
        {"comm_id": communication_id}
    )
    destinataires = [dict(row) for row in destinataires_query]
    
    # Calculer des statistiques sur les réceptions
    receptions = db.query(ReceptionCommunication).filter(
        ReceptionCommunication.communication_id == communication_id
    ).all()
    
    total_envois = len(receptions)
    total_lus = sum(1 for r in receptions if r.est_lu)
    
    statistiques = {
        "total_envois": total_envois,
        "total_lus": total_lus,
        "taux_lecture": (total_lus / total_envois * 100) if total_envois > 0 else 0,
        "canaux": {}
    }
    
    # Compter les envois par canal
    for reception in receptions:
        canal = reception.canal_envoi
        if canal not in statistiques["canaux"]:
            statistiques["canaux"][canal] = 0
        statistiques["canaux"][canal] += 1
    
    # Construire la réponse détaillée
    response = {
        **communication.__dict__,
        "pieces_jointes": pieces_jointes,
        "destinataires": destinataires,
        "statistiques": statistiques
    }
    
    return response

@router.put("/{communication_id}", response_model=CommunicationSchema)
async def update_communication(
    communication_id: int = Path(..., description="ID de la communication"),
    communication_update: CommunicationUpdate = Depends(),
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Met à jour une communication existante
    Nécessite le rôle d'enseignant ou supérieur
    """
    db_communication = db.query(Communication).filter(Communication.id == communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication non trouvée"
        )
    
    # Vérifier que l'utilisateur est l'expéditeur ou a un rôle de direction
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_communication.expediteur_id != user_id and 
        not any(role in ["directeur_discipline", "directeur_etudes", "prefet", "secretaire", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de modifier cette communication"
        )
    
    # Vérifier si la communication a déjà été envoyée
    if db_communication.statut == StatutCommunication.ENVOYE:
        # Seuls les rôles de direction peuvent modifier après envoi
        if not any(role in ["directeur_discipline", "directeur_etudes", "prefet", "secretaire", "admin", "super_admin"] for role in user_roles):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cette communication a déjà été envoyée et ne peut plus être modifiée"
            )
    
    # Mise à jour des champs
    update_data = communication_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_communication, key, value)
    
    # Si le statut passe à ENVOYE, définir la date d'envoi
    if "statut" in update_data and update_data["statut"] == StatutCommunication.ENVOYE:
        db_communication.date_envoi = datetime.now()
    
    try:
        db.commit()
        db.refresh(db_communication)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_communication.tenant_id, f"communications*")
        
        # Si le statut passe à ENVOYE, déclencher l'envoi
        if "statut" in update_data and update_data["statut"] == StatutCommunication.ENVOYE:
            # Utiliser une tâche asynchrone pour envoyer la communication
            await publish_message(
                "communication.envoyer",
                {
                    "communication_id": db_communication.id,
                    "type": db_communication.type.value,
                    "expediteur_id": db_communication.expediteur_id,
                    "titre": db_communication.titre
                },
                db_communication.tenant_id
            )
        
        return db_communication
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de la communication"
        )

@router.post("/pieces-jointes", response_model=PieceJointeSchema, status_code=status.HTTP_201_CREATED)
async def upload_piece_jointe(
    fichier: UploadFile = File(...),
    tenant_id: str = Form(...),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Télécharge une pièce jointe pour les communications
    """
    try:
        # Lire le contenu du fichier
        contenu = await fichier.read()
        taille = len(contenu)
        
        # Dans un système réel, vous stockeriez le fichier dans un système de stockage (S3, etc.)
        # Ici, nous simulons simplement l'URL de stockage
        url = f"/storage/pieces-jointes/{tenant_id}/{fichier.filename}"
        
        # Créer l'entrée de pièce jointe
        piece_jointe = PieceJointe(
            nom_fichier=fichier.filename,
            type_fichier=fichier.content_type,
            taille=taille,
            url=url,
            tenant_id=tenant_id
        )
        
        db.add(piece_jointe)
        db.commit()
        db.refresh(piece_jointe)
        
        return piece_jointe
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors du téléchargement d'une pièce jointe: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du téléchargement de la pièce jointe"
        )

@router.post("/envoyer/{communication_id}", status_code=status.HTTP_202_ACCEPTED)
async def envoyer_communication_endpoint(
    communication_id: int = Path(..., description="ID de la communication"),
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Envoie une communication existante aux destinataires
    Nécessite le rôle d'enseignant ou supérieur
    """
    db_communication = db.query(Communication).filter(Communication.id == communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication non trouvée"
        )
    
    # Vérifier que la communication n'a pas déjà été envoyée
    if db_communication.statut == StatutCommunication.ENVOYE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette communication a déjà été envoyée"
        )
    
    # Mettre à jour le statut et la date d'envoi
    db_communication.statut = StatutCommunication.ENVOYE
    db_communication.date_envoi = datetime.now()
    
    try:
        db.commit()
        
        # Utiliser une tâche asynchrone pour envoyer la communication
        await publish_message(
            "communication.envoyer",
            {
                "communication_id": db_communication.id,
                "type": db_communication.type.value,
                "expediteur_id": db_communication.expediteur_id,
                "titre": db_communication.titre
            },
            db_communication.tenant_id
        )
        
        return {
            "status": "accepted",
            "message": "Envoi de la communication en cours",
            "communication_id": communication_id
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de l'envoi de la communication"
        )

@router.post("/signature", response_model=SignatureCommunicationSchema, status_code=status.HTTP_201_CREATED)
async def signer_communication(
    signature: SignatureCommunicationCreate,
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Signe une communication par un parent
    """
    # Vérifier que la communication existe
    db_communication = db.query(Communication).filter(Communication.id == signature.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication non trouvée"
        )
    
    # Vérifier que la communication nécessite une signature
    if not db_communication.necessite_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette communication ne nécessite pas de signature"
        )
    
    # Vérifier que l'utilisateur est bien le parent de l'élève
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if "parent" not in user_roles or user_id != signature.parent_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de signer cette communication"
        )
    
    # Vérifier si une signature existe déjà
    existing_signature = db.query(SignatureCommunication).filter(
        SignatureCommunication.communication_id == signature.communication_id,
        SignatureCommunication.parent_id == signature.parent_id,
        SignatureCommunication.eleve_id == signature.eleve_id
    ).first()
    
    if existing_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette communication a déjà été signée par ce parent pour cet élève"
        )
    
    try:
        # Créer la signature avec la date actuelle
        db_signature = SignatureCommunication(**signature.dict(), date_signature=datetime.now())
        
        db.add(db_signature)
        db.commit()
        db.refresh(db_signature)
        
        # Notifier l'expéditeur de la signature
        await publish_message(
            "communication.signature",
            {
                "communication_id": db_signature.communication_id,
                "parent_id": db_signature.parent_id,
                "eleve_id": db_signature.eleve_id,
                "date_signature": db_signature.date_signature.isoformat(),
                "commentaire": db_signature.commentaire
            },
            signature.tenant_id
        )
        
        return db_signature
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la signature d'une communication: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la signature de la communication"
        )

@router.get("/receptions/{communication_id}", response_model=List[ReceptionCommunicationSchema])
@tenant_aware_cache(expire=300)
async def get_receptions(
    communication_id: int = Path(..., description="ID de la communication"),
    est_lu: Optional[bool] = Query(None, description="Filtrer par statut de lecture"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Récupère la liste des réceptions pour une communication
    Nécessite le rôle d'enseignant ou supérieur
    """
    # Vérifier que la communication existe
    db_communication = db.query(Communication).filter(Communication.id == communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication non trouvée"
        )
    
    # Construire la requête
    query = db.query(ReceptionCommunication).filter(
        ReceptionCommunication.communication_id == communication_id
    )
    
    # Filtrer par statut de lecture si spécifié
    if est_lu is not None:
        query = query.filter(ReceptionCommunication.est_lu == est_lu)
    
    # Tri par date d'envoi
    query = query.order_by(ReceptionCommunication.date_envoi.desc())
    
    # Pagination
    receptions = query.offset(skip).limit(limit).all()
    
    return receptions

# Fonction auxiliaire pour envoyer une communication
async def envoyer_communication(communication_id: int, tenant_id: str, db: Session):
    """
    Fonction pour envoyer une communication aux destinataires
    Appelée en tâche de fond après la création ou la mise à jour d'une communication
    """
    try:
        # Récupérer la communication
        communication = db.query(Communication).filter(Communication.id == communication_id).first()
        
        if not communication:
            logger.error(f"Communication {communication_id} non trouvée lors de l'envoi")
            return
        
        # Récupérer les destinataires
        destinataires_query = db.execute(
            "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
            {"comm_id": communication_id}
        )
        destinataires = [dict(row) for row in destinataires_query]
        
        if not destinataires:
            logger.warning(f"Aucun destinataire trouvé pour la communication {communication_id}")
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
            # Déterminer le canal d'envoi (app, email, sms)
            # Dans un système réel, cela dépendrait des préférences de l'utilisateur
            canal = "app"  # Par défaut, envoi dans l'application
            
            # Créer l'enregistrement de réception
            reception = ReceptionCommunication(
                communication_id=communication_id,
                destinataire_id=user["id"],
                destinataire_type=user["type"],
                canal_envoi=canal,
                tenant_id=tenant_id
            )
            
            db.add(reception)
        
        db.commit()
        
        # Publier un message pour notification
        await publish_message(
            "communication.envoyee",
            {
                "communication_id": communication.id,
                "type": communication.type.value,
                "titre": communication.titre,
                "expediteur_id": communication.expediteur_id,
                "nb_destinataires": len(utilisateurs)
            },
            tenant_id
        )
        
        logger.info(f"Communication {communication_id} envoyée à {len(utilisateurs)} destinataires")
    
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi de la communication {communication_id}: {str(e)}")
        # Vous pourriez définir le statut de la communication comme "ÉCHEC" ici
