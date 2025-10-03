"""
API endpoints pour la gestion des événements scolaires
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging
from datetime import datetime, date, time

from ..db.database import get_db
from ..models.communication import (
    Communication, Evenement, ReceptionCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication, TypeEvenement
)
from ..schemas.communication import (
    Evenement as EvenementSchema,
    EvenementCreate,
    EvenementUpdate,
    EvenementDetail
)
from ..utils.auth import verify_token, directeur_or_higher, secretaire_or_higher
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.messaging import publish_message, publish_task

# Configuration du logger
logger = logging.getLogger("communication-service.evenements")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=EvenementDetail, status_code=status.HTTP_201_CREATED)
async def create_evenement(
    evenement: EvenementCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Crée un nouvel événement scolaire
    Nécessite le rôle de secrétaire ou supérieur
    """
    try:
        # Créer d'abord la communication associée
        db_communication = Communication(**evenement.communication.dict(exclude={"destinataires", "pieces_jointes_ids"}))
        
        # Forcer le type à EVENEMENT
        db_communication.type = TypeCommunication.EVENEMENT
        
        # Si l'événement est à envoyer immédiatement, définir la date d'envoi
        if db_communication.statut == StatutCommunication.ENVOYE:
            db_communication.date_envoi = datetime.now()
        
        db.add(db_communication)
        db.commit()
        db.refresh(db_communication)
        
        # Créer ensuite l'événement
        db_evenement = Evenement(
            communication_id=db_communication.id,
            type_evenement=evenement.type_evenement,
            date_debut=evenement.date_debut,
            date_fin=evenement.date_fin,
            heure_debut=evenement.heure_debut,
            heure_fin=evenement.heure_fin,
            lieu=evenement.lieu,
            organisateur=evenement.organisateur,
            participants_requis=evenement.participants_requis,
            mots_cles=evenement.mots_cles,
            tenant_id=evenement.tenant_id
        )
        
        db.add(db_evenement)
        db.commit()
        db.refresh(db_evenement)
        
        # Ajouter les pièces jointes si fournies
        if evenement.communication.pieces_jointes_ids:
            # Ajouter les pièces jointes
            db.execute(
                "INSERT INTO pieces_jointes_communication (communication_id, piece_jointe_id) "
                "SELECT :comm_id, id FROM pieces_jointes WHERE id IN :piece_ids",
                {
                    "comm_id": db_communication.id, 
                    "piece_ids": tuple(evenement.communication.pieces_jointes_ids)
                }
            )
            db.commit()
        
        # Ajouter les destinataires
        if evenement.communication.destinataires:
            for dest in evenement.communication.destinataires:
                db.execute(
                    "INSERT INTO destinataires_communication (communication_id, groupe_id, type_destinataire, tenant_id) "
                    "VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)",
                    {
                        "comm_id": db_communication.id,
                        "groupe_id": dest.groupe_id,
                        "type_dest": dest.type_destinataire,
                        "tenant_id": evenement.tenant_id
                    }
                )
            db.commit()
        
        # Si l'événement est à envoyer immédiatement, planifier l'envoi en tâche de fond
        if db_communication.statut == StatutCommunication.ENVOYE:
            background_tasks.add_task(
                envoyer_evenement,
                db_evenement.id,
                evenement.tenant_id,
                db
            )
        
        # Récupérer les données complètes pour la réponse
        result = {
            **db_evenement.__dict__,
            "communication": db_communication
        }
        
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création de l'événement"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'un événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de l'événement"
        )

@router.get("/", response_model=List[EvenementSchema])
@tenant_aware_cache(expire=300)
async def get_evenements(
    type_evenement: Optional[TypeEvenement] = Query(None, description="Filtrer par type d'événement"),
    date_debut: Optional[date] = Query(None, description="Filtrer par date de début"),
    date_fin: Optional[date] = Query(None, description="Filtrer par date de fin"),
    lieu: Optional[str] = Query(None, description="Filtrer par lieu"),
    organisateur: Optional[str] = Query(None, description="Filtrer par organisateur"),
    mots_cles: Optional[str] = Query(None, description="Filtrer par mots-clés"),
    a_venir: Optional[bool] = Query(None, description="Si vrai, renvoie seulement les événements à venir"),
    expediteur_id: Optional[int] = Query(None, description="Filtrer par expéditeur"),
    statut: Optional[StatutCommunication] = Query(None, description="Filtrer par statut"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des événements scolaires
    Possibilité de filtrer par type, dates, lieu, organisateur, mots-clés et expéditeur
    """
    # Construire la requête de base avec jointure sur Communication
    query = db.query(Evenement).join(
        Communication, Evenement.communication_id == Communication.id
    )
    
    # Application des filtres
    if type_evenement:
        query = query.filter(Evenement.type_evenement == type_evenement)
    
    if date_debut:
        query = query.filter(Evenement.date_debut >= date_debut)
    
    if date_fin:
        query = query.filter(Evenement.date_fin <= date_fin)
    
    if lieu:
        query = query.filter(Evenement.lieu.like(f"%{lieu}%"))
    
    if organisateur:
        query = query.filter(Evenement.organisateur.like(f"%{organisateur}%"))
    
    if mots_cles:
        query = query.filter(Evenement.mots_cles.like(f"%{mots_cles}%"))
    
    if a_venir is not None and a_venir:
        today = date.today()
        query = query.filter(Evenement.date_debut >= today)
    
    if expediteur_id:
        query = query.filter(Communication.expediteur_id == expediteur_id)
    
    if statut:
        query = query.filter(Communication.statut == statut)
    
    # Tri par date de début de l'événement, les plus proches d'abord
    query = query.order_by(Evenement.date_debut.asc())
    
    # Pagination
    evenements = query.offset(skip).limit(limit).all()
    
    return evenements

@router.get("/{evenement_id}", response_model=EvenementDetail)
@tenant_aware_cache(expire=300)
async def get_evenement(
    evenement_id: int = Path(..., description="ID de l'événement"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère un événement par son ID avec les détails associés
    """
    # Récupérer l'événement
    evenement = db.query(Evenement).filter(Evenement.id == evenement_id).first()
    
    if not evenement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Événement non trouvé"
        )
    
    # Récupérer la communication associée
    communication = db.query(Communication).filter(Communication.id == evenement.communication_id).first()
    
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
    
    # Calculer des statistiques sur les réceptions
    receptions = db.query(ReceptionCommunication).filter(
        ReceptionCommunication.communication_id == communication.id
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
    communication_detail = {
        **communication.__dict__,
        "pieces_jointes": pieces_jointes,
        "destinataires": destinataires,
        "statistiques": statistiques
    }
    
    result = {
        **evenement.__dict__,
        "communication": communication_detail
    }
    
    return result

@router.put("/{evenement_id}", response_model=EvenementSchema)
async def update_evenement(
    evenement_id: int = Path(..., description="ID de l'événement"),
    evenement_update: EvenementUpdate = Depends(),
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Met à jour un événement existant
    Nécessite le rôle de secrétaire ou supérieur
    """
    db_evenement = db.query(Evenement).filter(Evenement.id == evenement_id).first()
    
    if not db_evenement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Événement non trouvé"
        )
    
    # Récupérer la communication associée
    db_communication = db.query(Communication).filter(Communication.id == db_evenement.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que l'utilisateur a le rôle approprié
    user_roles = token.get("roles", [])
    
    # Mise à jour des champs
    update_data = evenement_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_evenement, key, value)
    
    try:
        db.commit()
        db.refresh(db_evenement)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_evenement.tenant_id, f"evenements*")
        
        return db_evenement
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'un événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de l'événement"
        )

@router.post("/envoyer/{evenement_id}", status_code=status.HTTP_202_ACCEPTED)
async def envoyer_evenement_endpoint(
    evenement_id: int = Path(..., description="ID de l'événement"),
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Envoie un événement existant aux destinataires
    Nécessite le rôle de secrétaire ou supérieur
    """
    db_evenement = db.query(Evenement).filter(Evenement.id == evenement_id).first()
    
    if not db_evenement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Événement non trouvé"
        )
    
    # Récupérer la communication associée
    db_communication = db.query(Communication).filter(Communication.id == db_evenement.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que l'événement n'a pas déjà été envoyé
    if db_communication.statut == StatutCommunication.ENVOYE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cet événement a déjà été envoyé"
        )
    
    # Mettre à jour le statut et la date d'envoi
    db_communication.statut = StatutCommunication.ENVOYE
    db_communication.date_envoi = datetime.now()
    
    try:
        db.commit()
        
        # Publier un message pour envoyer l'événement
        await publish_message(
            "evenement.envoyer",
            {
                "evenement_id": db_evenement.id,
                "communication_id": db_communication.id,
                "type": db_evenement.type_evenement.value,
                "expediteur_id": db_communication.expediteur_id,
                "titre": db_communication.titre,
                "date_debut": db_evenement.date_debut.isoformat() if db_evenement.date_debut else None,
                "date_fin": db_evenement.date_fin.isoformat() if db_evenement.date_fin else None
            },
            db_evenement.tenant_id
        )
        
        return {
            "status": "accepted",
            "message": "Envoi de l'événement en cours",
            "evenement_id": evenement_id
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi d'un événement: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de l'envoi de l'événement"
        )

@router.get("/calendrier/{annee}/{mois}", response_model=Dict[str, List[EvenementDetail]])
@tenant_aware_cache(expire=300)
async def get_calendrier_evenements(
    annee: int = Path(..., description="Année du calendrier"),
    mois: int = Path(..., ge=1, le=12, description="Mois du calendrier (1-12)"),
    type_evenement: Optional[TypeEvenement] = Query(None, description="Filtrer par type d'événement"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère les événements pour un mois spécifique, organisés par jour
    Utile pour afficher un calendrier d'événements
    """
    # Vérifier que l'année et le mois sont valides
    try:
        # Date du premier jour du mois
        premier_jour = date(annee, mois, 1)
        
        # Date du dernier jour du mois (on utilise le premier jour du mois suivant moins un jour)
        if mois == 12:
            dernier_jour = date(annee + 1, 1, 1)
        else:
            dernier_jour = date(annee, mois + 1, 1)
        
        dernier_jour = date.fromordinal(dernier_jour.toordinal() - 1)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Date invalide"
        )
    
    # Récupérer tous les événements du mois
    query = db.query(Evenement).join(
        Communication, Evenement.communication_id == Communication.id
    ).filter(
        Communication.statut == StatutCommunication.ENVOYE,
        # Événements qui commencent ou finissent dans le mois, ou qui englobent le mois entier
        (
            (Evenement.date_debut >= premier_jour) & (Evenement.date_debut <= dernier_jour) |
            (Evenement.date_fin >= premier_jour) & (Evenement.date_fin <= dernier_jour) |
            (Evenement.date_debut <= premier_jour) & (Evenement.date_fin >= dernier_jour)
        )
    )
    
    # Filtrer par type d'événement si spécifié
    if type_evenement:
        query = query.filter(Evenement.type_evenement == type_evenement)
    
    # Tri par date de début
    evenements = query.order_by(Evenement.date_debut.asc(), Evenement.heure_debut.asc()).all()
    
    # Organiser les événements par jour
    calendrier = {}
    
    for evenement in evenements:
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == evenement.communication_id).first()
        
        # Récupérer les pièces jointes
        pieces_jointes_query = db.execute(
            "SELECT p.* FROM pieces_jointes p "
            "JOIN pieces_jointes_communication pc ON p.id = pc.piece_jointe_id "
            "WHERE pc.communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        pieces_jointes = [dict(row) for row in pieces_jointes_query]
        
        # Construire la réponse détaillée
        communication_detail = {
            **communication.__dict__,
            "pieces_jointes": pieces_jointes
        }
        
        evenement_detail = {
            **evenement.__dict__,
            "communication": communication_detail
        }
        
        # Déterminer les jours du mois concernés par l'événement
        debut = max(evenement.date_debut, premier_jour) if evenement.date_debut else premier_jour
        fin = min(evenement.date_fin, dernier_jour) if evenement.date_fin else debut
        
        # Pour chaque jour de l'événement
        current_day = debut
        while current_day <= fin:
            if current_day.month == mois and current_day.year == annee:
                jour_str = str(current_day.day)
                if jour_str not in calendrier:
                    calendrier[jour_str] = []
                calendrier[jour_str].append(evenement_detail)
            
            # Passer au jour suivant
            current_day = date.fromordinal(current_day.toordinal() + 1)
    
    return calendrier

@router.get("/publics", response_model=List[EvenementDetail])
@tenant_aware_cache(expire=300)
async def get_evenements_publics(
    type_evenement: Optional[TypeEvenement] = Query(None, description="Filtrer par type d'événement"),
    debut: Optional[date] = Query(None, description="Date de début pour la recherche"),
    fin: Optional[date] = Query(None, description="Date de fin pour la recherche"),
    a_venir: Optional[bool] = Query(True, description="Si vrai, renvoie seulement les événements à venir"),
    mots_cles: Optional[str] = Query(None, description="Filtrer par mots-clés"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(10, ge=1, le=50, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db)
):
    """
    Récupère la liste des événements publics
    Accessible sans authentification
    """
    # Construire la requête pour les événements publics
    query = db.query(Evenement).join(
        Communication, Evenement.communication_id == Communication.id
    ).filter(
        Communication.statut == StatutCommunication.ENVOYE
    )
    
    # Filtrer par type d'événement si spécifié
    if type_evenement:
        query = query.filter(Evenement.type_evenement == type_evenement)
    
    # Filtrer par date de début
    if debut:
        query = query.filter(Evenement.date_debut >= debut)
    
    # Filtrer par date de fin
    if fin:
        query = query.filter(Evenement.date_debut <= fin)
    
    # Filtrer les événements à venir
    if a_venir:
        today = date.today()
        query = query.filter(Evenement.date_debut >= today)
    
    # Filtrer par mots-clés si spécifiés
    if mots_cles:
        # Diviser les mots-clés et rechercher chacun d'eux
        for mot in mots_cles.split(','):
            mot = mot.strip()
            if mot:
                query = query.filter(Evenement.mots_cles.like(f"%{mot}%"))
    
    # Tri par date de début
    query = query.order_by(Evenement.date_debut.asc(), Evenement.heure_debut.asc())
    
    # Pagination
    evenements = query.offset(skip).limit(limit).all()
    
    # Récupérer les détails pour chaque événement
    results = []
    for evenement in evenements:
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == evenement.communication_id).first()
        
        # Récupérer les pièces jointes
        pieces_jointes_query = db.execute(
            "SELECT p.* FROM pieces_jointes p "
            "JOIN pieces_jointes_communication pc ON p.id = pc.piece_jointe_id "
            "WHERE pc.communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        pieces_jointes = [dict(row) for row in pieces_jointes_query]
        
        # Construire la réponse détaillée
        communication_detail = {
            **communication.__dict__,
            "pieces_jointes": pieces_jointes,
            # Ne pas inclure les destinataires et statistiques pour les événements publics
        }
        
        result = {
            **evenement.__dict__,
            "communication": communication_detail
        }
        
        results.append(result)
    
    return results

# Fonction auxiliaire pour envoyer un événement
async def envoyer_evenement(evenement_id: int, tenant_id: str, db: Session):
    """
    Fonction pour envoyer un événement aux destinataires
    Appelée en tâche de fond après la création ou la mise à jour d'un événement
    """
    try:
        # Récupérer l'événement
        evenement = db.query(Evenement).filter(Evenement.id == evenement_id).first()
        
        if not evenement:
            logger.error(f"Événement {evenement_id} non trouvé lors de l'envoi")
            return
        
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == evenement.communication_id).first()
        
        if not communication:
            logger.error(f"Communication {evenement.communication_id} non trouvée lors de l'envoi de l'événement {evenement_id}")
            return
        
        # Récupérer les destinataires
        destinataires_query = db.execute(
            "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        destinataires = [dict(row) for row in destinataires_query]
        
        if not destinataires:
            logger.warning(f"Aucun destinataire trouvé pour l'événement {evenement_id}")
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
            # Déterminer le canal d'envoi
            canal = "app,email"
            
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
            "evenement.envoye",
            {
                "evenement_id": evenement.id,
                "communication_id": communication.id,
                "type": evenement.type_evenement.value,
                "titre": communication.titre,
                "nb_destinataires": len(utilisateurs),
                "date_debut": evenement.date_debut.isoformat() if evenement.date_debut else None
            },
            tenant_id
        )
        
        logger.info(f"Événement {evenement_id} envoyé à {len(utilisateurs)} destinataires")
    
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi de l'événement {evenement_id}: {str(e)}")
