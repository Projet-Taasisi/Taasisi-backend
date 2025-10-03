"""Service de gestion des validations et demandes de modification.

Ce module implémente la logique métier pour:
- La gestion des demandes de modification de notes après clôture
- Le processus de validation des notes par les titulaires et directeurs d'études
- Les statistiques sur les validations et modifications
"""
import logging
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any, Tuple

from sqlalchemy import func, and_, or_, desc
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError

from app.models.evaluation import ValidationNote, Evaluation, Periode, StatutPeriode, Note
from app.models.validation import DemandeModificationNote
from app.schemas.validation import (
    DemandeModificationNoteCreate,
    DemandeModificationNoteUpdate,
    DemandeModificationNoteResponse,
    StatutDemandeModification
)
from app.schemas.evaluation import (
    ValidationNote as ValidationNoteSchema,
    ValidationNoteCreate,
    ValidationNoteUpdate
)
from app.utils.points_security import check_note_modification_allowed, check_student_payment_status
from app.utils.notifications import (
    notify_demande_modification_created,
    notify_demande_modification_processed
)

# Configuration du logger
logger = logging.getLogger("evaluation-service.validation-service")

# Constantes
ROLES_ADMIN = ["directeur_etudes", "prefet", "admin"]


async def get_modification_requests(
    db: Session,
    statut: Optional[StatutDemandeModification] = None,
    initiateur_id: Optional[int] = None,
    user_id: Optional[int] = None,
    user_roles: Optional[List[str]] = None,
    skip: int = 0,
    limit: int = 100
) -> List[DemandeModificationNoteResponse]:
    """Récupère la liste des demandes de modification filtrées selon les critères.
    
    Args:
        db: Session de base de données
        statut: Filtre par statut de la demande
        initiateur_id: Filtre par ID de l'initiateur
        user_id: ID de l'utilisateur faisant la requête (pour filtrage par rôle)
        user_roles: Liste des rôles de l'utilisateur
        skip: Nombre d'éléments à sauter pour la pagination
        limit: Nombre maximum d'éléments à retourner
        
    Returns:
        Liste des demandes de modification
    """
    # Construire la requête de base avec joinedload pour éviter DetachedInstanceError
    query = db.query(DemandeModificationNote).options(
        joinedload(DemandeModificationNote.note)
    )
    
    # Filtrer par statut si spécifié
    if statut:
        query = query.filter(DemandeModificationNote.statut == statut)
    
    # Filtrer par initiateur si spécifié
    if initiateur_id:
        query = query.filter(DemandeModificationNote.initiateur_id == initiateur_id)
    
    # Filtrer selon le rôle de l'utilisateur
    if user_roles and user_id:
        # Les administrateurs et directeurs des études voient toutes les demandes
        if not any(role in ROLES_ADMIN for role in user_roles):
            # Les titulaires ne voient que les demandes concernant leurs classes
            if "titulaire" in user_roles:
                # Récupérer les IDs des classes dont l'utilisateur est titulaire
                titulaire_classes = db.query(Note.classe_id).filter(
                    Note.id.in_(
                        db.query(DemandeModificationNote.note_id)
                    )
                ).join(
                    db.query("classe_titulaire").filter_by(titulaire_id=user_id)
                ).distinct()
                query = query.filter(
                    DemandeModificationNote.note_id.in_(
                        db.query(Note.id).filter(Note.classe_id.in_(titulaire_classes))
                    )
                )
            # Les enseignants ne voient que leurs propres demandes
            elif "enseignant" in user_roles:
                query = query.filter(DemandeModificationNote.initiateur_id == user_id)
            # Les autres utilisateurs ne voient rien
            else:
                return []
    
    # Appliquer la pagination
    query = query.order_by(desc(DemandeModificationNote.date_creation)).offset(skip).limit(limit)
    
    # Exécuter la requête
    demandes = query.all()
    
    return demandes


async def create_modification_request(
    db: Session,
    demande: DemandeModificationNoteCreate,
    user_id: int,
    user_nom: str
) -> DemandeModificationNoteResponse:
    """Crée une nouvelle demande de modification de note.
    
    Args:
        db: Session de base de données
        demande: Données de la demande de modification
        user_id: ID de l'utilisateur initiant la demande
        user_nom: Nom de l'utilisateur pour les notifications
        
    Returns:
        La demande de modification créée
        
    Raises:
        HTTPException: Si la note n'existe pas ou si la modification n'est pas autorisée
    """
    # Vérifier que la note existe avec joinedload pour avoir les relations
    note = db.query(Note).options(
        joinedload(Note.evaluation).joinedload(Evaluation.periode)
    ).filter(Note.id == demande.note_id).first()
    
    if not note:
        raise ValueError("Note non trouvée")
    
    # Extraire les informations nécessaires
    periode = note.evaluation.periode
    eleve_id = note.eleve_id
    cours_id = note.evaluation.cours_id
    
    # Vérifier que la modification est autorisée
    if not await check_note_modification_allowed(db, note):
        raise ValueError("Modification de note non autorisée pour cette période")
    
    try:
        # Créer la demande
        nouvelle_demande = DemandeModificationNote(
            note_id=note.id,
            valeur_actuelle=note.valeur,
            valeur_proposee=demande.valeur_proposee,
            justification=demande.justification,
            initiateur_id=user_id,
            statut=StatutDemandeModification.EN_ATTENTE,
            date_creation=datetime.now()
        )
        
        db.add(nouvelle_demande)
        db.commit()
        db.refresh(nouvelle_demande)
        
        # Envoyer une notification asynchrone au préfet
        try:
            await notify_demande_modification_created(
                demande_id=nouvelle_demande.id,
                note_id=note.id,
                eleve_id=eleve_id,
                cours_id=cours_id,
                initiateur_nom=user_nom,
                valeur_actuelle=note.valeur,
                valeur_proposee=demande.valeur_proposee,
                justification=demande.justification
            )
        except Exception as e:
            logger.warning(f"Impossible d'envoyer la notification: {str(e)}")
        
        return nouvelle_demande
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'une demande de modification: {str(e)}")
        raise


async def get_modification_request_by_id(
    db: Session,
    demande_id: int,
    user_id: Optional[int] = None,
    user_roles: Optional[List[str]] = None
) -> DemandeModificationNoteResponse:
    """Récupère une demande de modification par son ID.
    
    Args:
        db: Session de base de données
        demande_id: ID de la demande de modification
        user_id: ID de l'utilisateur faisant la requête
        user_roles: Liste des rôles de l'utilisateur
        
    Returns:
        La demande de modification
        
    Raises:
        ValueError: Si la demande n'existe pas ou si l'utilisateur n'a pas les droits
    """
    # Récupérer la demande avec joinedload pour éviter DetachedInstanceError
    demande = db.query(DemandeModificationNote).options(
        joinedload(DemandeModificationNote.note)
    ).filter(DemandeModificationNote.id == demande_id).first()
    
    if not demande:
        raise ValueError("Demande de modification non trouvée")
    
    # Vérifier les droits d'accès
    if user_roles and user_id:
        # Administrateurs et directeurs des études peuvent tout voir
        if any(role in ROLES_ADMIN for role in user_roles):
            return demande
        
        # Titulaires peuvent voir les demandes concernant leurs classes
        if "titulaire" in user_roles:
            # Vérifier si la note concerne une classe dont l'utilisateur est titulaire
            est_titulaire_classe = db.query(func.count()).filter(
                and_(
                    "classe_titulaire.titulaire_id" == user_id,
                    "classe_titulaire.classe_id" == demande.note.classe_id
                )
            ).scalar() > 0
            
            if est_titulaire_classe:
                return demande
        
        # Enseignants peuvent voir leurs propres demandes
        if "enseignant" in user_roles and demande.initiateur_id == user_id:
            return demande
        
        # Accès refusé
        raise ValueError("Accès non autorisé à cette demande de modification")
    
    return demande


async def process_modification_request(
    db: Session,
    demande_id: int,
    update: DemandeModificationNoteUpdate,
    processeur_id: int,
    processeur_nom: str
) -> DemandeModificationNoteResponse:
    """Traite une demande de modification (approbation ou rejet).
    
    Args:
        db: Session de base de données
        demande_id: ID de la demande de modification
        update: Données de mise à jour (approbation, rejet, commentaire)
        processeur_id: ID de l'utilisateur traitant la demande
        processeur_nom: Nom de l'utilisateur traitant la demande
        
    Returns:
        La demande de modification mise à jour
        
    Raises:
        ValueError: Si la demande n'existe pas, a déjà été traitée, 
                   ou si l'utilisateur n'a pas les droits
    """
    # Récupérer la demande avec joinedload pour éviter DetachedInstanceError
    demande = db.query(DemandeModificationNote).options(
        joinedload(DemandeModificationNote.note)
    ).filter(DemandeModificationNote.id == demande_id).first()
    
    if not demande:
        raise ValueError("Demande de modification non trouvée")
    
    # Vérifier que la demande est en attente
    if demande.statut != StatutDemandeModification.EN_ATTENTE:
        raise ValueError("Cette demande a déjà été traitée")
    
    try:
        # Mise à jour de la demande
        demande.statut = update.statut
        demande.commentaire = update.commentaire
        demande.processeur_id = processeur_id
        demande.date_traitement = datetime.now()
        
        # Si approuvée, modifier la note
        if update.statut == StatutDemandeModification.APPROUVEE:
            note = demande.note
            note.valeur = demande.valeur_proposee
            note.date_modification = datetime.now()
            note.modifie_par = processeur_id
        
        db.commit()
        db.refresh(demande)
        
        # Envoyer une notification
        try:
            await notify_demande_modification_processed(
                demande_id=demande.id,
                note_id=demande.note_id,
                initiateur_id=demande.initiateur_id,
                processeur_nom=processeur_nom,
                statut=update.statut,
                commentaire=update.commentaire
            )
        except Exception as e:
            logger.warning(f"Impossible d'envoyer la notification: {str(e)}")
        
        return demande
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors du traitement de la demande: {str(e)}")
        raise


async def get_validation_statistics(
    db: Session,
    periode_id: int,
    classe_id: Optional[int] = None
) -> Dict[str, Any]:
    """Récupère des statistiques sur les validations pour une période.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        classe_id: Optionnel, ID de la classe pour filtrer
        
    Returns:
        Dictionnaire contenant les statistiques
    """
    # Requête de base pour compter les validations
    query = db.query(ValidationNote).options(
        joinedload(ValidationNote.evaluation)
    ).filter(
        ValidationNote.evaluation.has(Evaluation.periode_id == periode_id)
    )
    
    # Filtrer par classe si spécifié
    if classe_id:
        query = query.filter(ValidationNote.evaluation.has(Evaluation.classe_id == classe_id))
    
    # Compter les validations par statut
    total = query.count()
    validees_titulaire = query.filter(ValidationNote.verifie_titulaire == True).count()
    validees_directeur = query.filter(ValidationNote.valide_directeur == True).count()
    
    # Compter les cours uniques attendus pour cette période
    cours_attendus_query = db.query(func.count(func.distinct(Evaluation.cours_id))).filter(
        Evaluation.periode_id == periode_id
    )
    if classe_id:
        cours_attendus_query = cours_attendus_query.filter(Evaluation.classe_id == classe_id)
    cours_attendus = cours_attendus_query.scalar() or 0
    
    # Calcul des pourcentages
    pourcentage_soumis = (total / cours_attendus * 100) if cours_attendus > 0 else 0
    pourcentage_verifie = (validees_titulaire / total * 100) if total > 0 else 0
    pourcentage_valide = (validees_directeur / total * 100) if total > 0 else 0
    
    return {
        "periode_id": periode_id,
        "classe_id": classe_id,
        "cours_attendus": cours_attendus,
        "total_soumis": total,
        "validees_titulaire": validees_titulaire,
        "validees_directeur": validees_directeur,
        "pourcentage_soumis": round(pourcentage_soumis, 2),
        "pourcentage_verifie": round(pourcentage_verifie, 2),
        "pourcentage_valide": round(pourcentage_valide, 2),
        "est_complete": validees_directeur == cours_attendus
    }
