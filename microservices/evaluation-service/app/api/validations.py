"""
API endpoints pour la gestion du processus de validation des notes
Implémente le flux de travail: enseignant → titulaire → directeur des études
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, Body
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
import logging
from datetime import datetime, date, timedelta

from ..db.database import get_async_db
from ..models.evaluation import ValidationNote, Evaluation, Periode, StatutPeriode, Note
from ..models.validation import DemandeModificationNote
from ..schemas.evaluation import (
    ValidationNote as ValidationNoteSchema,
    ValidationNoteCreate
)
from ..schemas.validation import (
    DemandeModificationNoteCreate,
    DemandeModificationNoteUpdate,
    DemandeModificationNoteResponse,
    StatutDemandeModification
)
from ..utils.auth import (
    verify_token,
    enseignant_or_higher,
    titulaire_or_higher,
    directeur_etudes_or_higher
)
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.notifications import (
    notify_demande_modification_created,
    notify_demande_modification_processed
)
from ..utils.messaging import publish_message

# Configuration du logger
logger = logging.getLogger("evaluation-service.validations")

# Création du routeur
router = APIRouter()


@router.post("/demandes-modification", response_model=DemandeModificationNoteResponse, status_code=status.HTTP_201_CREATED)
async def demander_modification_note(
    demande: DemandeModificationNoteCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Crée une demande de modification de note après clôture d'une période
    Cette demande doit être approuvée par le préfet avant d'être appliquée
    Nécessite le rôle de directeur des études ou supérieur
    """
    # Vérifier que la note existe
    note = db.query(Note).filter(Note.id == demande.note_id).first()
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note non trouvée"
        )
    
    # Vérifier que l'évaluation est clôturée (sinon, modification directe possible)
    evaluation = db.query(Evaluation).filter(Evaluation.id == note.evaluation_id).first()
    if not evaluation.est_cloturee:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La période n'est pas clôturée, vous pouvez modifier la note directement"
        )
    
    # Vérifier qu'il n'y a pas déjà une demande en cours pour cette note
    demande_existante = db.query(DemandeModificationNote).filter(
        DemandeModificationNote.note_id == demande.note_id,
        DemandeModificationNote.statut == StatutDemandeModification.EN_ATTENTE
    ).first()
    
    if demande_existante:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Une demande de modification est déjà en cours pour cette note"
        )
    
    # Créer la demande de modification
    try:
        # Récupérer les informations de l'utilisateur
        initiateur_id = token.get("user_id")
        initiateur_nom = token.get("name", "Directeur des études")
        
        nouvelle_demande = DemandeModificationNote(
            note_id=demande.note_id,
            valeur_actuelle=note.valeur,
            valeur_proposee=demande.valeur_proposee,
            justification=demande.justification,
            initiateur_id=initiateur_id,
            initiateur_nom=initiateur_nom,
            statut=StatutDemandeModification.EN_ATTENTE
        )
        
        db.add(nouvelle_demande)
        db.commit()
        db.refresh(nouvelle_demande)
        
        # Récupérer des informations supplémentaires pour la notification
        eleve_id = note.eleve_id
        cours_id = evaluation.cours_id
        
        # Envoyer une notification asynchrone au préfet
        # Note: Dans le contexte réel, cela devrait être exécuté avec asyncio.create_task
        # pour ne pas bloquer la réponse API, mais nous simplifions ici
        try:
            await notify_demande_modification_created(
                demande_id=nouvelle_demande.id,
                note_id=note.id,
                eleve_id=eleve_id,
                cours_id=cours_id,
                initiateur_nom=initiateur_nom,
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
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la demande de modification"
        )


@router.get("/demandes-modification", response_model=list[DemandeModificationNoteResponse], status_code=status.HTTP_200_OK)
@tenant_aware_cache(expire=300)
async def lister_demandes_modification(
    statut: Optional[StatutDemandeModification] = Query(None, description="Filtrer par statut"),
    initiateur_id: Optional[int] = Query(None, description="Filtrer par initiateur"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des demandes de modification
    Accessible à tous les utilisateurs authentifiés, mais filtré selon le rôle
    """
    # Construire la requête de base
    query = db.query(DemandeModificationNote)
    
    # Filtrer par statut si spécifié
    if statut:
        query = query.filter(DemandeModificationNote.statut == statut)
    
    # Filtrer par initiateur si spécifié
    if initiateur_id:
        query = query.filter(DemandeModificationNote.initiateur_id == initiateur_id)
    
    # Appliquer des filtres selon le rôle de l'utilisateur
    user_roles = token.get("roles", [])
    user_id = token.get("user_id")
    
    # Si l'utilisateur n'est ni directeur des études, ni préfet, ni admin, il ne voit que ses propres demandes
    if not any(role in user_roles for role in ["directeur_etudes", "prefet", "admin", "super_admin"]):
        query = query.filter(DemandeModificationNote.initiateur_id == user_id)
    
    # Appliquer la pagination
    demandes = query.order_by(DemandeModificationNote.date_creation.desc()).offset(skip).limit(limit).all()
    
    return demandes


@router.get("/demandes-modification/{demande_id}", response_model=DemandeModificationNoteResponse, status_code=status.HTTP_200_OK)
@tenant_aware_cache(expire=300)
async def obtenir_demande_modification(
    demande_id: int = Path(..., description="ID de la demande de modification"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une demande de modification par son ID
    Accessible à tous les utilisateurs authentifiés avec les bons droits
    """
    # Récupérer la demande
    demande = db.query(DemandeModificationNote).filter(DemandeModificationNote.id == demande_id).first()
    
    if not demande:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demande de modification non trouvée"
        )
    
    # Vérifier les droits d'accès
    user_roles = token.get("roles", [])
    user_id = token.get("user_id")
    
    # Si l'utilisateur n'est ni directeur des études, ni préfet, ni admin, 
    # il ne peut voir que ses propres demandes
    if not any(role in user_roles for role in ["directeur_etudes", "prefet", "admin", "super_admin"]) \
            and demande.initiateur_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas les droits pour accéder à cette demande"
        )
    
    return demande


@router.put("/demandes-modification/{demande_id}/traitement-prefet", response_model=DemandeModificationNoteResponse, status_code=status.HTTP_200_OK)
async def traiter_demande_modification(
    demande_id: int = Path(..., description="ID de la demande de modification"),
    update: DemandeModificationNoteUpdate = Body(..., description="Mise à jour de la demande"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Traite une demande de modification (approbation ou rejet)
    Accessible uniquement au préfet
    """
    # Vérifier que l'utilisateur est bien un préfet
    user_roles = token.get("roles", [])
    if "prefet" not in user_roles and not any(role in user_roles for role in ["admin", "super_admin"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seul le préfet peut traiter les demandes de modification"
        )
    
    # Récupérer la demande
    demande = db.query(DemandeModificationNote).filter(DemandeModificationNote.id == demande_id).first()
    
    if not demande:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demande de modification non trouvée"
        )
    
    # Vérifier que la demande est en attente
    if demande.statut != StatutDemandeModification.EN_ATTENTE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La demande ne peut pas être traitée car elle est déjà {demande.statut}"
        )
    
    try:
        # Mettre à jour le statut de la demande
        demande.statut = update.statut
        demande.commentaire_validateur = update.commentaire_validateur
        demande.validateur_id = token.get("user_id")
        demande.validateur_nom = token.get("name", "Préfet")
        demande.date_validation = datetime.utcnow()
        
        # Si la demande est approuvée, appliquer la modification à la note
        if update.statut == StatutDemandeModification.APPROUVEE:
            # Récupérer la note
            note = db.query(Note).filter(Note.id == demande.note_id).first()
            
            if note:
                # Sauvegarder l'ancienne valeur pour l'audit
                ancienne_valeur = note.valeur
                
                # Mettre à jour la note
                note.valeur = demande.valeur_proposee
                note.est_modifiee = True
                note.modifie_par = demande.initiateur_id
                note.raison_modification = f"Modification approuvée par le préfet (demande #{demande_id}): {demande.justification}"
                
                # Marquer la demande comme appliquée
                demande.statut = StatutDemandeModification.APPLIQUEE
                demande.date_application = datetime.utcnow()
                
                # Créer une entrée d'audit (à adapter selon votre modèle d'audit)
                from ..models.audit import AuditNote
                audit = AuditNote(
                    note_id=note.id,
                    valeur_precedente=ancienne_valeur,
                    valeur_nouvelle=note.valeur,
                    motif=demande.justification,
                    modifie_par_id=demande.initiateur_id,
                    modifie_par_role="directeur_etudes",
                    ip_address=None
                )
                db.add(audit)
        
        db.commit()
        db.refresh(demande)
        
        # Envoyer une notification asynchrone au directeur des études
        try:
            await notify_demande_modification_processed(
                demande_id=demande.id,
                note_id=demande.note_id,
                initiateur_id=demande.initiateur_id,
                statut=demande.statut.value,
                validateur_nom=demande.validateur_nom,
                commentaire=demande.commentaire_validateur
            )
        except Exception as e:
            logger.warning(f"Impossible d'envoyer la notification: {str(e)}")
        
        return demande
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors du traitement d'une demande de modification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors du traitement de la demande de modification"
        )


@router.get("/demandes-modification/statistiques", status_code=status.HTTP_200_OK)
@tenant_aware_cache(expire=600)
async def statistiques_demandes_modification(
    debut: Optional[date] = Query(None, description="Date de début pour la période de statistiques"),
    fin: Optional[date] = Query(None, description="Date de fin pour la période de statistiques"),
    initiateur_id: Optional[int] = Query(None, description="Filtrer par initiateur"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Récupère des statistiques sur les demandes de modification
    Accessible uniquement au directeur des études ou supérieur
    """
    # Construire la requête de base
    query = db.query(DemandeModificationNote)
    
    # Appliquer les filtres de date
    if debut:
        query = query.filter(DemandeModificationNote.date_creation >= debut)
    if fin:
        # Ajouter un jour à la date de fin pour inclure toute la journée
        fin_avec_jour = fin + timedelta(days=1)
        query = query.filter(DemandeModificationNote.date_creation < fin_avec_jour)
    
    # Filtrer par initiateur si spécifié
    if initiateur_id:
        query = query.filter(DemandeModificationNote.initiateur_id == initiateur_id)
        
    # Obtenir le total des demandes
    total_demandes = query.count()
    
    # Obtenir les stats par statut
    stats_par_statut = {}
    for statut_enum in StatutDemandeModification:
        statut = statut_enum.value
        count = query.filter(DemandeModificationNote.statut == statut_enum).count()
        pourcentage = (count / total_demandes * 100) if total_demandes > 0 else 0
        stats_par_statut[statut] = {
            "nombre": count,
            "pourcentage": round(pourcentage, 2)
        }
    
    # Calculer le temps moyen de traitement (en heures) pour les demandes traitées
    traitees_query = query.filter(DemandeModificationNote.date_validation.isnot(None))
    demandes_traitees = traitees_query.all()
    
    temps_traitement_total = 0
    nb_demandes_traitees = len(demandes_traitees)
    
    for d in demandes_traitees:
        if d.date_validation and d.date_creation:
            delta = d.date_validation - d.date_creation
            temps_traitement_total += delta.total_seconds() / 3600  # Conversion en heures
    
    temps_traitement_moyen = (
        round(temps_traitement_total / nb_demandes_traitees, 2)
        if nb_demandes_traitees > 0
        else 0
    )
    
    # Calculer le taux d'approbation
    approuvees = stats_par_statut.get(StatutDemandeModification.APPROUVEE.value, {}).get("nombre", 0)
    appliquees = stats_par_statut.get(StatutDemandeModification.APPLIQUEE.value, {}).get("nombre", 0)
    total_approuvees = approuvees + appliquees
    
    rejetees = stats_par_statut.get(StatutDemandeModification.REJETEE.value, {}).get("nombre", 0)
    total_traitees = total_approuvees + rejetees
    
    taux_approbation = (
        round((total_approuvees / total_traitees) * 100, 2)
        if total_traitees > 0
        else 0
    )
    
    # Préparer la réponse
    return {
        "periode": {
            "debut": debut,
            "fin": fin
        },
        "total_demandes": total_demandes,
        "par_statut": stats_par_statut,
        "temps_traitement_moyen_heures": temps_traitement_moyen,
        "taux_approbation": taux_approbation,
        "total_approuvees": total_approuvees,
        "total_rejetees": rejetees,
        "total_en_attente": stats_par_statut.get(StatutDemandeModification.EN_ATTENTE.value, {}).get("nombre", 0),
        "total_annulees": stats_par_statut.get(StatutDemandeModification.ANNULEE.value, {}).get("nombre", 0)
    }


@router.delete("/demandes-modification/{demande_id}", status_code=status.HTTP_204_NO_CONTENT)
async def annuler_demande_modification(
    demande_id: int = Path(..., description="ID de la demande de modification"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Annule une demande de modification en attente
    Accessible uniquement au directeur des études ou supérieur
    """
    # Récupérer la demande
    demande = db.query(DemandeModificationNote).filter(DemandeModificationNote.id == demande_id).first()
    
    if not demande:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demande de modification non trouvée"
        )
    
    # Vérifier que la demande est en attente
    if demande.statut != StatutDemandeModification.EN_ATTENTE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La demande ne peut pas être annulée car elle est déjà {demande.statut}"
        )
    
    # Vérifier que l'utilisateur est l'initiateur de la demande ou un admin
    user_roles = token.get("roles", [])
    user_id = token.get("user_id")
    
    if demande.initiateur_id != user_id and not any(role in user_roles for role in ["admin", "super_admin"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas les droits pour annuler cette demande"
        )
    
    try:
        # Mettre à jour le statut de la demande
        demande.statut = StatutDemandeModification.ANNULEE
        
        db.commit()
        
        return None
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de l'annulation d'une demande de modification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de l'annulation de la demande de modification"
        )

@router.post("/", response_model=ValidationNoteSchema, status_code=status.HTTP_201_CREATED)
async def create_validation(
    validation: ValidationNoteCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée une nouvelle demande de validation des notes
    Utilisé par les enseignants pour soumettre leurs notes pour vérification
    Nécessite le rôle d'enseignant ou supérieur
    """
    # Vérifier que la période existe
    db_periode = db.query(Periode).filter(Periode.id == validation.periode_id).first()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Vérifier que la période est en statut REMISE_NOTES
    if db_periode.statut != StatutPeriode.REMISE_NOTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La période n'est pas en phase de remise des notes"
        )
    
    # Vérifier si une validation existe déjà pour ce cours et cette période
    existing_validation = db.query(ValidationNote).filter(
        ValidationNote.cours_id == validation.cours_id,
        ValidationNote.classe_id == validation.classe_id,
        ValidationNote.periode_id == validation.periode_id
    ).first()
    
    if existing_validation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une demande de validation existe déjà pour ce cours dans cette période"
        )
    
    # Vérifier que l'utilisateur est l'enseignant de ce cours
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (validation.enseignant_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de soumettre des notes pour ce cours"
        )
    
    try:
        # Créer la demande de validation avec la date de soumission
        validation_data = validation.dict()
        validation_data["date_soumission"] = datetime.now()
        
        db_validation = ValidationNote(**validation_data)
        db.add(db_validation)
        db.commit()
        db.refresh(db_validation)
        
        # Publier un message pour notifier le titulaire
        await publish_message(
            "validation.soumission",
            {
                "validation_id": db_validation.id,
                "cours_id": db_validation.cours_id,
                "classe_id": db_validation.classe_id,
                "periode_id": db_validation.periode_id,
                "enseignant_id": db_validation.enseignant_id,
                "titulaire_id": db_validation.titulaire_id
            },
            validation.tenant_id
        )
        
        return db_validation
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création d'une demande de validation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la demande de validation"
        )

@router.get("/", response_model=List[ValidationNoteSchema])
@tenant_aware_cache(expire=300)
async def get_validations(
    cours_id: Optional[int] = Query(None, description="Filtrer par cours"),
    classe_id: Optional[int] = Query(None, description="Filtrer par classe"),
    periode_id: Optional[int] = Query(None, description="Filtrer par période"),
    enseignant_id: Optional[int] = Query(None, description="Filtrer par enseignant"),
    titulaire_id: Optional[int] = Query(None, description="Filtrer par titulaire"),
    est_valide: Optional[bool] = Query(None, description="Filtrer par statut de validation"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des demandes de validation
    Possibilité de filtrer par cours, classe, période, enseignant, titulaire et statut
    """
    query = db.query(ValidationNote)
    
    # Application des filtres
    if cours_id is not None:
        query = query.filter(ValidationNote.cours_id == cours_id)
    
    if classe_id is not None:
        query = query.filter(ValidationNote.classe_id == classe_id)
    
    if periode_id is not None:
        query = query.filter(ValidationNote.periode_id == periode_id)
    
    if enseignant_id is not None:
        query = query.filter(ValidationNote.enseignant_id == enseignant_id)
    
    if titulaire_id is not None:
        query = query.filter(ValidationNote.titulaire_id == titulaire_id)
    
    if est_valide is not None:
        query = query.filter(ValidationNote.est_valide == est_valide)
    
    # Tri par date de soumission
    query = query.order_by(ValidationNote.date_soumission.desc())
    
    # Pagination
    validations = query.offset(skip).limit(limit).all()
    
    return validations

@router.get("/{validation_id}", response_model=ValidationNoteSchema)
@tenant_aware_cache(expire=300)
async def get_validation(
    validation_id: int = Path(..., description="ID de la demande de validation"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une demande de validation par son ID
    """
    validation = db.query(ValidationNote).filter(ValidationNote.id == validation_id).first()
    
    if validation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demande de validation non trouvée"
        )
    
    return validation

@router.put("/{validation_id}/verification", response_model=ValidationNoteSchema)
async def verification_titulaire(
    validation_id: int = Path(..., description="ID de la demande de validation"),
    commentaire: Optional[str] = Query(None, description="Commentaire du titulaire"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """
    Validation par le titulaire (étape 2 du processus)
    Nécessite le rôle de titulaire ou supérieur
    """
    db_validation = db.query(ValidationNote).filter(ValidationNote.id == validation_id).first()
    
    if db_validation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demande de validation non trouvée"
        )
    
    # Vérifier que la période est en statut VERIFICATION
    db_periode = db.query(Periode).filter(Periode.id == db_validation.periode_id).first()
    if db_periode.statut != StatutPeriode.VERIFICATION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La période n'est pas en phase de vérification par les titulaires"
        )
    
    # Vérifier que l'utilisateur est le titulaire assigné ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_validation.titulaire_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de vérifier ces notes"
        )
    
    # Vérifier que la demande a bien été soumise par l'enseignant
    if db_validation.date_soumission is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette demande n'a pas encore été soumise par l'enseignant"
        )
    
    # Mettre à jour la demande de validation
    db_validation.date_verification = datetime.now()
    
    if commentaire:
        db_validation.commentaire = commentaire
    
    try:
        db.commit()
        db.refresh(db_validation)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_validation.tenant_id, "validations*")
        
        # Publier un message pour notifier le directeur des études
        await publish_message(
            "validation.verification",
            {
                "validation_id": db_validation.id,
                "cours_id": db_validation.cours_id,
                "classe_id": db_validation.classe_id,
                "periode_id": db_validation.periode_id,
                "enseignant_id": db_validation.enseignant_id,
                "titulaire_id": db_validation.titulaire_id,
                "directeur_id": db_validation.directeur_id
            },
            db_validation.tenant_id
        )
        
        return db_validation
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la vérification d'une demande de validation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la vérification de la demande de validation"
        )

@router.put("/{validation_id}/validation", response_model=ValidationNoteSchema)
async def validation_directeur(
    validation_id: int = Path(..., description="ID de la demande de validation"),
    directeur_id: int = Query(..., description="ID du directeur des études"),
    est_valide: bool = Query(..., description="Valider ou rejeter la demande"),
    commentaire: Optional[str] = Query(None, description="Commentaire du directeur"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Validation finale par le directeur des études (étape 3 du processus)
    Nécessite le rôle de directeur des études ou supérieur
    """
    db_validation = db.query(ValidationNote).filter(ValidationNote.id == validation_id).first()
    
    if db_validation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demande de validation non trouvée"
        )
    
    # Vérifier que la période est en statut VALIDATION
    db_periode = db.query(Periode).filter(Periode.id == db_validation.periode_id).first()
    if db_periode.statut != StatutPeriode.VALIDATION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La période n'est pas en phase de validation par le directeur des études"
        )
    
    # Vérifier que l'utilisateur a le rôle de directeur des études ou supérieur
    user_roles = token.get("roles", [])
    
    if not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de valider ces notes"
        )
    
    # Vérifier que la demande a bien été vérifiée par le titulaire
    if db_validation.date_verification is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette demande n'a pas encore été vérifiée par le titulaire"
        )
    
    # Mettre à jour la demande de validation
    db_validation.directeur_id = directeur_id
    db_validation.date_validation = datetime.now()
    db_validation.est_valide = est_valide
    
    if commentaire:
        if db_validation.commentaire:
            db_validation.commentaire += f"\n\nDirecteur: {commentaire}"
        else:
            db_validation.commentaire = f"Directeur: {commentaire}"
    
    try:
        db.commit()
        db.refresh(db_validation)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_validation.tenant_id, "validations*")
        
        # Si les notes sont validées, clôturer les évaluations associées
        if est_valide:
            # Récupérer toutes les évaluations de ce cours pour cette période
            evaluations = db.query(Evaluation).filter(
                Evaluation.cours_id == db_validation.cours_id,
                Evaluation.periode_id == db_validation.periode_id
            ).all()
            
            # Clôturer les évaluations
            for eval in evaluations:
                eval.est_cloturee = True
            
            db.commit()
            await invalidate_cache_for_tenant(db_validation.tenant_id, "evaluations*")
        
        # Publier un message pour notifier l'enseignant et le titulaire
        await publish_message(
            "validation.finale",
            {
                "validation_id": db_validation.id,
                "cours_id": db_validation.cours_id,
                "classe_id": db_validation.classe_id,
                "periode_id": db_validation.periode_id,
                "enseignant_id": db_validation.enseignant_id,
                "titulaire_id": db_validation.titulaire_id,
                "directeur_id": db_validation.directeur_id,
                "est_valide": db_validation.est_valide,
                "commentaire": db_validation.commentaire
            },
            db_validation.tenant_id
        )
        
        return db_validation
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la validation finale d'une demande: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la validation finale de la demande"
        )

@router.get("/periode/{periode_id}/statut", status_code=status.HTTP_200_OK)
@tenant_aware_cache(expire=300)
async def get_statut_validations_periode(
    periode_id: int = Path(..., description="ID de la période"),
    classe_id: Optional[int] = Query(None, description="Filtrer par classe"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère le statut des validations pour une période donnée
    Fournit des statistiques sur les cours soumis, vérifiés et validés
    """
    # Vérifier que la période existe
    db_periode = db.query(Periode).filter(Periode.id == periode_id).first()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Construire la requête de base
    query = db.query(ValidationNote).filter(ValidationNote.periode_id == periode_id)
    
    # Filtrer par classe si spécifié
    if classe_id is not None:
        query = query.filter(ValidationNote.classe_id == classe_id)
    
    # Récupérer toutes les validations pour cette période
    validations = query.all()
    
    # Calculer les statistiques
    total_cours = len(validations)
    soumis = sum(1 for v in validations if v.date_soumission is not None)
    verifies = sum(1 for v in validations if v.date_verification is not None)
    valides = sum(1 for v in validations if v.est_valide)
    
    # Regrouper par classe
    classes = {}
    for v in validations:
        if v.classe_id not in classes:
            classes[v.classe_id] = {
                "total": 0,
                "soumis": 0,
                "verifies": 0,
                "valides": 0
            }
        
        classes[v.classe_id]["total"] += 1
        
        if v.date_soumission is not None:
            classes[v.classe_id]["soumis"] += 1
        
        if v.date_verification is not None:
            classes[v.classe_id]["verifies"] += 1
        
        if v.est_valide:
            classes[v.classe_id]["valides"] += 1
    
    return {
        "periode_id": periode_id,
        "statut_periode": db_periode.statut.value,
        "total_cours": total_cours,
        "soumis": soumis,
        "verifies": verifies,
        "valides": valides,
        "progression": {
            "soumission": (soumis / total_cours) * 100 if total_cours > 0 else 0,
            "verification": (verifies / total_cours) * 100 if total_cours > 0 else 0,
            "validation": (valides / total_cours) * 100 if total_cours > 0 else 0
        },
        "classes": classes
    }
