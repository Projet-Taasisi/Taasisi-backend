"""
API endpoints pour la gestion des communiqués officiels
Émis principalement par le Préfet, le Directeur des études ou le Secrétaire
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
import logging
from datetime import datetime, date

from ..db.database import get_db
from ..models.communication import (
    Communication, Communique, ReceptionCommunication, SignatureCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication, PorteeCommunication
)
from ..schemas.communication import (
    Communique as CommuniqueSchema,
    CommuniqueCreate,
    CommuniqueUpdate,
    CommuniqueDetail
)
from ..utils.auth import verify_token, directeur_or_higher, secretaire_or_higher, prefet_or_higher
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.messaging import publish_message, publish_task

# Configuration du logger
logger = logging.getLogger("communication-service.communiques")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=CommuniqueDetail, status_code=status.HTTP_201_CREATED)
async def create_communique(
    communique: CommuniqueCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Crée un nouveau communiqué officiel
    Nécessite le rôle de secrétaire, directeur ou préfet
    """
    try:
        # Créer d'abord la communication associée
        db_communication = Communication(**communique.communication.dict(exclude={"destinataires", "pieces_jointes_ids"}))
        
        # Forcer le type à COMMUNIQUE
        db_communication.type = TypeCommunication.COMMUNIQUE
        
        # Si le communiqué est à envoyer immédiatement, définir la date d'envoi
        if db_communication.statut == StatutCommunication.ENVOYE:
            db_communication.date_envoi = datetime.now()
        
        db.add(db_communication)
        db.commit()
        db.refresh(db_communication)
        
        # Créer ensuite le communiqué
        db_communique = Communique(
            communication_id=db_communication.id,
            reference=communique.reference,
            categorie=communique.categorie,
            est_publie_site=communique.est_publie_site,
            mots_cles=communique.mots_cles,
            date_effet=communique.date_effet,
            date_expiration=communique.date_expiration,
            tenant_id=communique.tenant_id
        )
        
        db.add(db_communique)
        db.commit()
        db.refresh(db_communique)
        
        # Ajouter les pièces jointes si fournies
        if communique.communication.pieces_jointes_ids:
            # Ajouter les pièces jointes
            db.execute(
                "INSERT INTO pieces_jointes_communication (communication_id, piece_jointe_id) "
                "SELECT :comm_id, id FROM pieces_jointes WHERE id IN :piece_ids",
                {
                    "comm_id": db_communication.id, 
                    "piece_ids": tuple(communique.communication.pieces_jointes_ids)
                }
            )
            db.commit()
        
        # Ajouter les destinataires
        if communique.communication.destinataires:
            for dest in communique.communication.destinataires:
                db.execute(
                    "INSERT INTO destinataires_communication (communication_id, groupe_id, type_destinataire, tenant_id) "
                    "VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)",
                    {
                        "comm_id": db_communication.id,
                        "groupe_id": dest.groupe_id,
                        "type_dest": dest.type_destinataire,
                        "tenant_id": communique.tenant_id
                    }
                )
            db.commit()
        
        # Si le communiqué est à envoyer immédiatement, planifier l'envoi en tâche de fond
        if db_communication.statut == StatutCommunication.ENVOYE:
            background_tasks.add_task(
                envoyer_communique,
                db_communique.id,
                communique.tenant_id,
                db
            )
        
        # Récupérer les données complètes pour la réponse
        result = {
            **db_communique.__dict__,
            "communication": db_communication
        }
        
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Erreur d'intégrité lors de la création du communiqué"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'un communiqué: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création du communiqué"
        )

@router.get("/", response_model=List[CommuniqueSchema])
@tenant_aware_cache(expire=300)
async def get_communiques(
    categorie: Optional[str] = Query(None, description="Filtrer par catégorie"),
    reference: Optional[str] = Query(None, description="Filtrer par référence"),
    est_publie_site: Optional[bool] = Query(None, description="Filtrer par publication sur le site"),
    date_effet_debut: Optional[date] = Query(None, description="Date d'effet de début pour filtrer"),
    date_effet_fin: Optional[date] = Query(None, description="Date d'effet de fin pour filtrer"),
    mots_cles: Optional[str] = Query(None, description="Filtrer par mots-clés"),
    expediteur_id: Optional[int] = Query(None, description="Filtrer par expéditeur"),
    statut: Optional[StatutCommunication] = Query(None, description="Filtrer par statut"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des communiqués officiels
    Possibilité de filtrer par catégorie, référence, publication, dates d'effet, mots-clés et expéditeur
    """
    # Construire la requête de base avec jointure sur Communication
    query = db.query(Communique).join(
        Communication, Communique.communication_id == Communication.id
    )
    
    # Application des filtres
    if categorie:
        query = query.filter(Communique.categorie == categorie)
    
    if reference:
        query = query.filter(Communique.reference.like(f"%{reference}%"))
    
    if est_publie_site is not None:
        query = query.filter(Communique.est_publie_site == est_publie_site)
    
    if date_effet_debut:
        query = query.filter(Communique.date_effet >= date_effet_debut)
    
    if date_effet_fin:
        query = query.filter(Communique.date_effet <= date_effet_fin)
    
    if mots_cles:
        query = query.filter(Communique.mots_cles.like(f"%{mots_cles}%"))
    
    if expediteur_id:
        query = query.filter(Communication.expediteur_id == expediteur_id)
    
    if statut:
        query = query.filter(Communication.statut == statut)
    
    # Tri par date de création de la communication, les plus récentes d'abord
    query = query.order_by(Communication.date_creation.desc())
    
    # Pagination
    communiques = query.offset(skip).limit(limit).all()
    
    return communiques

@router.get("/{communique_id}", response_model=CommuniqueDetail)
@tenant_aware_cache(expire=300)
async def get_communique(
    communique_id: int = Path(..., description="ID du communiqué"),
    db: Session = Depends(get_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère un communiqué par son ID avec les détails associés
    """
    # Récupérer le communiqué
    communique = db.query(Communique).filter(Communique.id == communique_id).first()
    
    if not communique:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communiqué non trouvé"
        )
    
    # Récupérer la communication associée
    communication = db.query(Communication).filter(Communication.id == communique.communication_id).first()
    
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
    
    # Récupérer le nombre de signatures (pour les communiqués qui nécessitent une signature)
    nb_signatures = db.query(SignatureCommunication).filter(
        SignatureCommunication.communication_id == communication.id
    ).count() if communication.necessite_signature else 0
    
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
        "nb_signatures": nb_signatures,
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
        **communique.__dict__,
        "communication": communication_detail
    }
    
    return result

@router.put("/{communique_id}", response_model=CommuniqueSchema)
async def update_communique(
    communique_id: int = Path(..., description="ID du communiqué"),
    communique_update: CommuniqueUpdate = Depends(),
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Met à jour un communiqué existant
    Nécessite le rôle de secrétaire, directeur ou préfet
    """
    db_communique = db.query(Communique).filter(Communique.id == communique_id).first()
    
    if not db_communique:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communiqué non trouvé"
        )
    
    # Récupérer la communication associée
    db_communication = db.query(Communication).filter(Communication.id == db_communique.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que l'utilisateur a le rôle approprié selon le statut du communiqué
    user_roles = token.get("roles", [])
    
    # Si le communiqué a déjà été envoyé, seul le préfet ou directeur peut le modifier
    if db_communication.statut == StatutCommunication.ENVOYE:
        if not any(role in ["prefet", "directeur_etudes", "admin", "super_admin"] for role in user_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Seul le préfet ou le directeur des études peut modifier un communiqué déjà envoyé"
            )
    
    # Mise à jour des champs
    update_data = communique_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_communique, key, value)
    
    try:
        db.commit()
        db.refresh(db_communique)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_communique.tenant_id, f"communiques*")
        
        return db_communique
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'un communiqué: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour du communiqué"
        )

@router.post("/envoyer/{communique_id}", status_code=status.HTTP_202_ACCEPTED)
async def envoyer_communique_endpoint(
    communique_id: int = Path(..., description="ID du communiqué"),
    necessite_signature: bool = Query(False, description="Si le communiqué nécessite une signature des parents"),
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Envoie un communiqué existant aux destinataires
    Nécessite le rôle de secrétaire, directeur ou préfet
    """
    db_communique = db.query(Communique).filter(Communique.id == communique_id).first()
    
    if not db_communique:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communiqué non trouvé"
        )
    
    # Récupérer la communication associée
    db_communication = db.query(Communication).filter(Communication.id == db_communique.communication_id).first()
    
    if not db_communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que le communiqué n'a pas déjà été envoyé
    if db_communication.statut == StatutCommunication.ENVOYE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce communiqué a déjà été envoyé"
        )
    
    # Mettre à jour le statut, la date d'envoi et l'option de signature
    db_communication.statut = StatutCommunication.ENVOYE
    db_communication.date_envoi = datetime.now()
    db_communication.necessite_signature = necessite_signature
    
    try:
        db.commit()
        
        # Utiliser une tâche asynchrone pour envoyer le communiqué
        await publish_message(
            "communique.envoyer",
            {
                "communique_id": db_communique.id,
                "communication_id": db_communication.id,
                "categorie": db_communique.categorie,
                "expediteur_id": db_communication.expediteur_id,
                "titre": db_communication.titre,
                "necessite_signature": necessite_signature
            },
            db_communique.tenant_id
        )
        
        return {
            "status": "accepted",
            "message": "Envoi du communiqué en cours",
            "communique_id": communique_id,
            "necessite_signature": necessite_signature
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi d'un communiqué: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de l'envoi du communiqué"
        )

@router.get("/signatures/{communique_id}", response_model=List[Dict[str, Any]])
@tenant_aware_cache(expire=300)
async def get_signatures_communique(
    communique_id: int = Path(..., description="ID du communiqué"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db),
    token: dict = Depends(secretaire_or_higher)
):
    """
    Récupère la liste des signatures pour un communiqué qui nécessite une signature
    Nécessite le rôle de secrétaire, directeur ou préfet
    """
    # Récupérer le communiqué
    communique = db.query(Communique).filter(Communique.id == communique_id).first()
    
    if not communique:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communiqué non trouvé"
        )
    
    # Récupérer la communication associée
    communication = db.query(Communication).filter(Communication.id == communique.communication_id).first()
    
    if not communication:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Communication associée non trouvée"
        )
    
    # Vérifier que le communiqué nécessite une signature
    if not communication.necessite_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce communiqué ne nécessite pas de signature"
        )
    
    # Récupérer les signatures
    signatures = db.query(SignatureCommunication).filter(
        SignatureCommunication.communication_id == communication.id
    ).order_by(SignatureCommunication.date_signature.desc()).offset(skip).limit(limit).all()
    
    # Formater les résultats
    results = []
    for signature in signatures:
        # Dans un système réel, récupérer les informations du parent et de l'élève
        # Ici, on simule ces informations
        parent_nom = f"Parent {signature.parent_id}"  # Placeholder
        eleve_nom = f"Élève {signature.eleve_id}"     # Placeholder
        
        results.append({
            "id": signature.id,
            "parent_id": signature.parent_id,
            "parent_nom": parent_nom,
            "eleve_id": signature.eleve_id,
            "eleve_nom": eleve_nom,
            "date_signature": signature.date_signature,
            "commentaire": signature.commentaire
        })
    
    return results

@router.get("/publies", response_model=List[CommuniqueDetail])
@tenant_aware_cache(expire=300)
async def get_communiques_publies(
    categorie: Optional[str] = Query(None, description="Filtrer par catégorie"),
    mots_cles: Optional[str] = Query(None, description="Filtrer par mots-clés"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(10, ge=1, le=50, description="Nombre maximum d'éléments à retourner"),
    db: Session = Depends(get_db)
):
    """
    Récupère la liste des communiqués publiés sur le site web
    Accessible sans authentification
    """
    # Construire la requête pour les communiqués publiés
    query = db.query(Communique).join(
        Communication, Communique.communication_id == Communication.id
    ).filter(
        Communique.est_publie_site == True,
        Communication.statut == StatutCommunication.ENVOYE
    )
    
    # Filtrer par catégorie si spécifiée
    if categorie:
        query = query.filter(Communique.categorie == categorie)
    
    # Filtrer par mots-clés si spécifiés
    if mots_cles:
        # Diviser les mots-clés et rechercher chacun d'eux
        for mot in mots_cles.split(','):
            mot = mot.strip()
            if mot:
                query = query.filter(Communique.mots_cles.like(f"%{mot}%"))
    
    # Filtrer par date d'expiration (ne pas afficher les communiqués expirés)
    today = date.today()
    query = query.filter(
        (Communique.date_expiration.is_(None)) | (Communique.date_expiration >= today)
    )
    
    # Tri par date de création de la communication, les plus récentes d'abord
    query = query.order_by(Communication.date_creation.desc())
    
    # Pagination
    communiques = query.offset(skip).limit(limit).all()
    
    # Récupérer les détails pour chaque communiqué
    results = []
    for communique in communiques:
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == communique.communication_id).first()
        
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
            # Ne pas inclure les destinataires et statistiques pour les communiqués publics
        }
        
        result = {
            **communique.__dict__,
            "communication": communication_detail
        }
        
        results.append(result)
    
    return results

# Fonction auxiliaire pour envoyer un communiqué
async def envoyer_communique(communique_id: int, tenant_id: str, db: Session):
    """
    Fonction pour envoyer un communiqué aux destinataires
    Appelée en tâche de fond après la création ou la mise à jour d'un communiqué
    """
    try:
        # Récupérer le communiqué
        communique = db.query(Communique).filter(Communique.id == communique_id).first()
        
        if not communique:
            logger.error(f"Communiqué {communique_id} non trouvé lors de l'envoi")
            return
        
        # Récupérer la communication associée
        communication = db.query(Communication).filter(Communication.id == communique.communication_id).first()
        
        if not communication:
            logger.error(f"Communication {communique.communication_id} non trouvée lors de l'envoi du communiqué {communique_id}")
            return
        
        # Récupérer les destinataires
        destinataires_query = db.execute(
            "SELECT * FROM destinataires_communication WHERE communication_id = :comm_id",
            {"comm_id": communication.id}
        )
        destinataires = [dict(row) for row in destinataires_query]
        
        if not destinataires:
            # Si aucun destinataire n'est spécifié, envoyer à toute l'école
            if communication.portee == PorteeCommunication.ECOLE:
                # Simuler l'envoi à tous les utilisateurs de l'école
                # Dans un système réel, cela impliquerait des appels au service des utilisateurs
                pass
            else:
                logger.warning(f"Aucun destinataire trouvé pour le communiqué {communique_id}")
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
            # Pour les communiqués officiels, envoyer par tous les canaux disponibles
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
        
        # Si le communiqué est publié sur le site, mettre à jour la date de publication
        if communique.est_publie_site:
            communique.date_publication = datetime.now()
            db.commit()
        
        # Publier un message pour confirmer l'envoi
        await publish_message(
            "communique.envoye",
            {
                "communique_id": communique.id,
                "communication_id": communication.id,
                "categorie": communique.categorie,
                "titre": communication.titre,
                "nb_destinataires": len(utilisateurs),
                "necessite_signature": communication.necessite_signature
            },
            tenant_id
        )
        
        logger.info(f"Communiqué {communique_id} envoyé à {len(utilisateurs)} destinataires")
    
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'envoi du communiqué {communique_id}: {str(e)}")
