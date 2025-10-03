"""API endpoints pour la gestion des évaluations.

Ce module fournit des endpoints pour gérer les évaluations (interrogations, devoirs, 
examens), ainsi que les notes attribuées aux élèves dans le cadre de ces évaluations.

Il permet également de tracer l'historique des modifications de notes pour des raisons
d'audit et de transparence.
"""
import logging
from datetime import date, datetime
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    HTTPException,
    Path,
    Query,
    Request,
    status,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_async_db
from app.utils.error_handlers import (
    handle_errors,
    NotFoundError,
    ValidationError as ServiceValidationError,
    BusinessLogicError,
    create_success_response
)
from app.models.evaluation import Evaluation, TypeEvaluation, Note
from app.models.audit import AuditNote as AuditNoteModel
from app.schemas.evaluation import (
    Evaluation as EvaluationSchema,
    EvaluationCreate,
    EvaluationUpdate,
    EvaluationDetail,
    Note as NoteSchema,
    NoteCreate,
    NoteBatchCreate,
    NoteUpdate,
    NoteDetail,
)
from app.schemas.audit import (
    JustificationModification,
    AuditNote as AuditNoteSchema,
)
from app.utils.auth import (
    verify_token,
    enseignant_or_higher,
    directeur_etudes_or_higher,
)
from app.utils.points_security import (
    check_note_modification_allowed,
    check_student_payment_status,
)
from app.utils.tenant_security import (
    get_tenant_id_from_request,
    verify_school_access,
    add_tenant_filter,
    ensure_record_belongs_to_tenant
)
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from app.utils.communication_service import publish_message

# Configuration du logger
logger = logging.getLogger("evaluation-service.evaluations")

# Création du routeur - pas de préfixe car il sera ajouté dans base.py
router = APIRouter()

@router.post("/", response_model=EvaluationSchema, status_code=status.HTTP_201_CREATED)
@handle_errors
async def create_evaluation(
    evaluation: EvaluationCreate,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée une nouvelle évaluation (interrogation, devoir, examen)
    Nécessite le rôle d'enseignant ou supérieur
    """
    # Vérifier l'accès à l'école
    tenant_id = get_tenant_id_from_request(request)
    verify_school_access(request, evaluation.ecole_id)
    
    # Création de la nouvelle évaluation
    db_evaluation = Evaluation(**evaluation.dict())
    db.add(db_evaluation)
    await db.commit()
    await db.refresh(db_evaluation)
    
    # Invalider le cache pour ce tenant
    await invalidate_cache_for_tenant(str(tenant_id), "evaluations*")
    
    return db_evaluation

@router.get("/", response_model=List[EvaluationSchema])
@tenant_aware_cache(expire=300)
async def get_evaluations(
    request: Request,
    cours_id: Optional[int] = Query(None, description="Filtrer par cours"),
    enseignant_id: Optional[int] = Query(None, description="Filtrer par enseignant"),
    periode_id: Optional[int] = Query(None, description="Filtrer par période"),
    type_evaluation: Optional[TypeEvaluation] = Query(None, description="Filtrer par type d'évaluation"),
    est_cloturee: Optional[bool] = Query(None, description="Filtrer par statut de clôture"),
    date_debut: Optional[date] = Query(None, description="Date de début pour filtrer"),
    date_fin: Optional[date] = Query(None, description="Date de fin pour filtrer"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des évaluations
    Possibilité de filtrer par cours, enseignant, période, type et statut
    """
    # SÉCURITÉ: Filtrage strict par tenant
    query = select(Evaluation)
    query = add_tenant_filter(query, Evaluation, request)
    
    # Application des filtres
    if cours_id is not None:
        query = query.where(Evaluation.cours_id == cours_id)
    
    if enseignant_id is not None:
        query = query.where(Evaluation.enseignant_id == enseignant_id)
    
    if periode_id is not None:
        query = query.where(Evaluation.periode_id == periode_id)
    
    if type_evaluation is not None:
        query = query.where(Evaluation.type == type_evaluation)
    
    if est_cloturee is not None:
        query = query.where(Evaluation.est_cloturee == est_cloturee)
    
    if date_debut is not None:
        query = query.where(Evaluation.date >= date_debut)
    
    if date_fin is not None:
        query = query.where(Evaluation.date <= date_fin)
    
    # Tri par date
    query = query.order_by(Evaluation.date.desc())
    
    # Pagination
    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    evaluations = result.scalars().all()
    
    return evaluations

@router.get("/{evaluation_id}", response_model=EvaluationDetail)
@tenant_aware_cache(expire=300)
async def get_evaluation(
    request: Request,
    evaluation_id: int = Path(..., description="ID de l'évaluation"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une évaluation par son ID avec des détails supplémentaires
    SÉCURISÉ: Isolation multi-tenant stricte
    """
    # SÉCURITÉ CRITIQUE: Récupérer tenant_id du token JWT
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    # SÉCURITÉ CRITIQUE: Requête avec filtrage tenant_id obligatoire
    query = select(Evaluation).where(
        Evaluation.id == evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    result = await db.execute(query)
    evaluation = result.scalar_one_or_none()
    
    if evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # Compter le nombre de notes
    count_query = select(Note).where(Note.evaluation_id == evaluation_id)
    count_result = await db.execute(count_query)
    nombre_notes = len(count_result.scalars().all())
    
    # Calculer la moyenne de la classe si des notes existent
    moyenne_classe = None
    if nombre_notes > 0:
        from sqlalchemy import func
        avg_query = select(func.avg(Note.valeur)).where(Note.evaluation_id == evaluation_id)
        avg_result = await db.execute(avg_query)
        moyenne_classe = avg_result.scalar()
    
    # Simuler la récupération des informations de cours et d'enseignant
    # Dans un système réel, ces informations proviendraient d'appels API au service des écoles
    cours_nom = f"Cours {evaluation.cours_id}"  # Placeholder
    enseignant_nom = f"Enseignant {evaluation.enseignant_id}"  # Placeholder
    periode_nom = f"Période {evaluation.periode_id}"  # Placeholder
    
    # Créer l'objet de réponse détaillé
    response = {
        **evaluation.__dict__,
        "cours_nom": cours_nom,
        "enseignant_nom": enseignant_nom,
        "periode_nom": periode_nom,
        "nombre_notes": nombre_notes,
        "moyenne_classe": moyenne_classe
    }
    
    return response

@router.put("/{evaluation_id}", response_model=EvaluationSchema)
async def update_evaluation(
    evaluation_update: EvaluationUpdate,
    request: Request,
    evaluation_id: int = Path(..., description="ID de l'évaluation"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Met à jour une évaluation
    Nécessite le rôle d'enseignant ou supérieur
    """
    # SÉCURITÉ CRITIQUE: Filtrage multi-tenant obligatoire
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    query = select(Evaluation).where(
        Evaluation.id == evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    result = await db.execute(query)
    db_evaluation = result.scalar_one_or_none()
    
    if db_evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # Vérifier que l'utilisateur est l'enseignant de cette évaluation ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_evaluation.enseignant_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de modifier cette évaluation"
        )
    
    # Vérifier si l'évaluation est déjà clôturée
    if db_evaluation.est_cloturee and not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette évaluation est clôturée et ne peut plus être modifiée"
        )
    
    # Mise à jour des champs
    update_data = evaluation_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_evaluation, key, value)
    
    try:
        await db.commit()
        await db.refresh(db_evaluation)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_evaluation.tenant_id, "evaluations*")
        
        return db_evaluation
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une évaluation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de l'évaluation"
        )

@router.delete("/{evaluation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_evaluation(
    request: Request,
    evaluation_id: int = Path(..., description="ID de l'évaluation"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Supprime une évaluation
    Nécessite le rôle de directeur des études ou supérieur
    """
    # SÉCURITÉ CRITIQUE: Filtrage multi-tenant obligatoire
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    query = select(Evaluation).where(
        Evaluation.id == evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    result = await db.execute(query)
    db_evaluation = result.scalar_one_or_none()
    
    if db_evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    tenant_id = db_evaluation.tenant_id
    
    try:
        # Supprimer toutes les notes associées
        delete_notes_query = select(Note).where(Note.evaluation_id == evaluation_id)
        notes_result = await db.execute(delete_notes_query)
        notes_to_delete = notes_result.scalars().all()
        for note in notes_to_delete:
            await db.delete(note)
        
        # Supprimer l'évaluation
        await db.delete(db_evaluation)
        await db.commit()
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(tenant_id, "evaluations*")
        await invalidate_cache_for_tenant(tenant_id, "notes*")
        
        return None
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la suppression d'une évaluation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la suppression de l'évaluation"
        )

@router.put("/{evaluation_id}/cloturer", response_model=EvaluationSchema)
async def cloturer_evaluation(
    request: Request,
    evaluation_id: int = Path(..., description="ID de l'évaluation"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Clôture une évaluation, empêchant les modifications ultérieures
    Nécessite le rôle d'enseignant ou supérieur
    """
    # SÉCURITÉ CRITIQUE: Filtrage multi-tenant obligatoire
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    query = select(Evaluation).where(
        Evaluation.id == evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    result = await db.execute(query)
    db_evaluation = result.scalar_one_or_none()
    
    if db_evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # Vérifier que l'utilisateur est l'enseignant de cette évaluation ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_evaluation.enseignant_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de clôturer cette évaluation"
        )
    
    # Clôturer l'évaluation
    db_evaluation.est_cloturee = True
    
    try:
        await db.commit()
        await db.refresh(db_evaluation)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_evaluation.tenant_id, "evaluations*")
        
        # Publier un message pour notification
        await publish_message(
            "evaluation.cloture",
            {
                "evaluation_id": db_evaluation.id,
                "cours_id": db_evaluation.cours_id,
                "enseignant_id": db_evaluation.enseignant_id,
                "periode_id": db_evaluation.periode_id,
                "titre": db_evaluation.titre,
                "type": db_evaluation.type.value,
                "date": db_evaluation.date.isoformat()
            },
            db_evaluation.tenant_id
        )
        
        return db_evaluation
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la clôture d'une évaluation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la clôture de l'évaluation"
        )

# Endpoints pour les notes
@router.post("/notes", response_model=NoteSchema, status_code=status.HTTP_201_CREATED)
async def create_note(
    note: NoteCreate,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée une nouvelle note d'évaluation
    Nécessite le rôle d'enseignant ou supérieur
    """
    # SÉCURITÉ CRITIQUE: Validation tenant_id obligatoire
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    # Vérifier que l'évaluation existe avec filtrage multi-tenant
    eval_query = select(Evaluation).where(
        Evaluation.id == note.evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    eval_result = await db.execute(eval_query)
    db_evaluation = eval_result.scalar_one_or_none()
    
    if db_evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # Vérifier que l'évaluation n'est pas clôturée
    if db_evaluation.est_cloturee:
        # Les directeurs des études peuvent modifier après clôture
        user_roles = token.get("roles", [])
        if not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cette évaluation est clôturée et ne peut plus être modifiée"
            )
    
    # Vérifier que l'utilisateur est l'enseignant de cette évaluation ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_evaluation.enseignant_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission d'ajouter des notes à cette évaluation"
        )
    
    # Vérifier si la note existe déjà pour cet élève
    existing_query = select(Note).where(
        Note.evaluation_id == note.evaluation_id,
        Note.eleve_id == note.eleve_id
    )
    existing_result = await db.execute(existing_query)
    existing_note = existing_result.scalar_one_or_none()
    
    if existing_note:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une note existe déjà pour cet élève dans cette évaluation"
        )
    
    try:
        # Création de la nouvelle note
        db_note = Note(**note.dict())
        db.add(db_note)
        await db.commit()
        await db.refresh(db_note)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(tenant_id, "notes*")
        
        return db_note
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la création d'une note: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création de la note"
        )

@router.post("/notes/batch", status_code=status.HTTP_201_CREATED)
async def create_notes_batch(
    notes_batch: NoteBatchCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Crée plusieurs notes d'évaluation en une seule requête
    Nécessite le rôle d'enseignant ou supérieur
    """
    # Vérifier que l'évaluation existe
    eval_query = select(Evaluation).where(Evaluation.id == notes_batch.evaluation_id)
    eval_result = await db.execute(eval_query)
    db_evaluation = eval_result.scalar_one_or_none()
    
    if db_evaluation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # Vérifier que l'évaluation n'est pas clôturée
    if db_evaluation.est_cloturee:
        # Les directeurs des études peuvent modifier après clôture
        user_roles = token.get("roles", [])
        if not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cette évaluation est clôturée et ne peut plus être modifiée"
            )
    
    # Vérifier que l'utilisateur est l'enseignant de cette évaluation ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_evaluation.enseignant_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission d'ajouter des notes à cette évaluation"
        )
    
    try:
        # Récupérer les élèves qui ont déjà une note
        existing_query = select(Note.eleve_id).where(
            Note.evaluation_id == notes_batch.evaluation_id
        )
        existing_result = await db.execute(existing_query)
        existing_eleves = existing_result.scalars().all()
        existing_eleve_ids = set(existing_eleves)
        
        # Compter les notes créées et mises à jour
        created_count = 0
        
        # Traiter chaque note dans le lot
        for note_data in notes_batch.notes:
            eleve_id = note_data.get("eleve_id")
            valeur = note_data.get("valeur")
            commentaire = note_data.get("commentaire")
            
            # Vérifier les valeurs obligatoires
            if eleve_id is None or valeur is None:
                continue
            
            # Vérifier si la note existe déjà
            if eleve_id in existing_eleve_ids:
                # Mettre à jour la note existante
                from sqlalchemy import func, update
                update_query = (
                    update(Note)
                    .where(
                        Note.evaluation_id == notes_batch.evaluation_id,
                        Note.eleve_id == eleve_id
                    )
                    .values(
                        valeur=valeur,
                        commentaire=commentaire,
                        modifie_le=func.now()
                    )
                )
                await db.execute(update_query)
            else:
                # Créer une nouvelle note
                db_note = Note(
                    evaluation_id=notes_batch.evaluation_id,
                    eleve_id=eleve_id,
                    valeur=valeur,
                    commentaire=commentaire,
                    tenant_id=notes_batch.tenant_id,
                    cree_par=notes_batch.cree_par
                )
                db.add(db_note)
                created_count += 1
                existing_eleve_ids.add(eleve_id)
        
        db.commit()
        
        # Invalider le cache pour ce tenant
        background_tasks.add_task(
            invalidate_cache_for_tenant,
            notes_batch.tenant_id,
            "notes*"
        )
        
        # Envoyer une notification aux parents pour chaque note créée
        for note_data in notes_batch.notes:
            eleve_id = note_data.get("eleve_id")
            valeur = note_data.get("valeur")
            commentaire = note_data.get("commentaire")
            
            # Vérifier les valeurs obligatoires
            if eleve_id is None or valeur is None:
                continue
            
            # Vérifier si la note existe déjà
            if eleve_id in existing_eleve_ids:
                continue
            
            try:
                background_tasks.add_task(
                    db.query(Note).filter(
                        Note.evaluation_id == notes_batch.evaluation_id,
                        Note.eleve_id == eleve_id
                    ).first().id,
                    db,
                    check_student_payment_status
                )
            except Exception as e:
                logger.warning(f"Impossible d'envoyer la notification aux parents: {str(e)}")
        
        return {
            "status": "success",
            "message": f"{created_count} notes créées avec succès",
            "evaluation_id": notes_batch.evaluation_id
        }
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la création en lot de notes: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création en lot des notes"
        )

@router.get("/notes/{note_id}", response_model=NoteDetail)
@tenant_aware_cache(expire=300)
async def get_note(
    note_id: int = Path(..., description="ID de la note"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère une note par son ID avec des détails supplémentaires
    SÉCURISÉ: Isolation multi-tenant stricte
    """
    # SÉCURITÉ CRITIQUE: Récupérer tenant_id du token JWT
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    # SÉCURITÉ CRITIQUE: Requête avec filtrage tenant_id obligatoire
    note_query = select(Note).where(
        Note.id == note_id,
        Note.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    note_result = await db.execute(note_query)
    note = note_result.scalar_one_or_none()
    
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note non trouvée ou accès non autorisé"
        )
    
    # SÉCURITÉ CRITIQUE: Récupérer l'évaluation avec filtrage tenant_id
    eval_query = select(Evaluation).where(
        Evaluation.id == note.evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    eval_result = await db.execute(eval_query)
    evaluation = eval_result.scalar_one_or_none()
    
    if not evaluation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Évaluation non trouvée"
        )
    
    # SÉCURITÉ: Vérifier le statut de paiement des frais scolaires pour l'accès aux points
    await check_student_payment_status(note.eleve_id, evaluation.ecole_id, token)
    
    # Simuler la récupération des informations d'élève et de cours
    # Dans un système réel, ces informations proviendraient d'appels API au service des écoles
    eleve_nom = f"Élève {note.eleve_id}"  # Placeholder
    eleve_matricule = f"MATR-{note.eleve_id}"  # Placeholder
    cours_nom = f"Cours {evaluation.cours_id}"  # Placeholder
    
    # Créer l'objet de réponse détaillé avec isolation multi-tenant garantie
    response = {
        **note.__dict__,
        "eleve_nom": eleve_nom,
        "eleve_matricule": eleve_matricule,
        "evaluation_titre": evaluation.titre,
        "evaluation_max_points": evaluation.max_points,
        "cours_nom": cours_nom
    }
    
    return response

@router.get("/notes", response_model=List[NoteSchema])
@tenant_aware_cache(expire=300)
async def get_notes(
    request: Request,
    evaluation_id: Optional[int] = Query(None, description="Filtrer par évaluation"),
    eleve_id: Optional[int] = Query(None, description="Filtrer par élève"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des notes
    Possibilité de filtrer par évaluation et élève
    """
    # SÉCURITÉ CRITIQUE: Filtrage multi-tenant obligatoire
    query = select(Note)
    query = add_tenant_filter(query, Note, request)
    
    # Application des filtres
    if evaluation_id is not None:
        query = query.where(Note.evaluation_id == evaluation_id)
    
    if eleve_id is not None:
        query = query.where(Note.eleve_id == eleve_id)
    
    # Pagination
    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    notes = result.scalars().all()
    
    return notes

@router.put("/notes/{note_id}", response_model=NoteSchema)
async def update_note(
    note_update: NoteUpdate,
    request: Request,
    justification: JustificationModification = Body(..., description="Justification de la modification"),
    note_id: int = Path(..., description="ID de la note"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(enseignant_or_higher)
):
    """
    Met à jour une note d'évaluation
    Nécessite le rôle d'enseignant ou supérieur
    """
    # SÉCURITÉ CRITIQUE: Validation tenant_id obligatoire
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    # Vérifier que l'utilisateur a le droit de modifier cette note (sécurité renforcée)
    await check_note_modification_allowed(note_id, db, token)
    
    note_query = select(Note).where(
        Note.id == note_id,
        Note.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    note_result = await db.execute(note_query)
    db_note = note_result.scalar_one_or_none()
    
    if db_note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note non trouvée"
        )
    
    # Récupérer l'évaluation associée avec filtrage tenant
    eval_query = select(Evaluation).where(
        Evaluation.id == db_note.evaluation_id,
        Evaluation.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    eval_result = await db.execute(eval_query)
    db_evaluation = eval_result.scalar_one_or_none()
    
    # Vérifier que l'évaluation n'est pas clôturée
    if db_evaluation.est_cloturee:
        # Les directeurs des études peuvent modifier après clôture
        user_roles = token.get("roles", [])
        if not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cette évaluation est clôturée et ne peut plus être modifiée"
            )
        
        # Si l'évaluation est clôturée et que la note est modifiée, marquer comme modifiée
        update_data = note_update.dict(exclude_unset=True)
        if "valeur" in update_data:
            db_note.est_modifiee = True
            db_note.modifie_par = token.get("user_id")
            
            # Si raison_modification n'est pas fournie pour une modification après clôture
            if "raison_modification" not in update_data or not update_data["raison_modification"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Une raison de modification est requise pour modifier une note après clôture"
                )
    
    # Vérifier que l'utilisateur est l'enseignant de cette évaluation ou a un rôle supérieur
    user_id = token.get("user_id")
    user_roles = token.get("roles", [])
    
    if (db_evaluation.enseignant_id != user_id and 
        not any(role in ["directeur_etudes", "prefet", "admin", "super_admin"] for role in user_roles)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas la permission de modifier cette note"
        )
    
    # Mise à jour des champs
    update_data = note_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_note, key, value)
    
    try:
        await db.commit()
        await db.refresh(db_note)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_note.tenant_id, "notes*")
        
        return db_note
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'une note: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour de la note"
        )

@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    request: Request,
    note_id: int = Path(..., description="ID de la note"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Supprime une note
    Nécessite le rôle de directeur des études ou supérieur
    """
    # SÉCURITÉ CRITIQUE: Validation tenant_id obligatoire
    tenant_id = str(token.get("ecole_id") or token.get("tenant_id"))
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant ID manquant dans le token"
        )
    
    note_query = select(Note).where(
        Note.id == note_id,
        Note.tenant_id == tenant_id  # ISOLATION MULTI-TENANT STRICTE
    )
    note_result = await db.execute(note_query)
    db_note = note_result.scalar_one_or_none()
    
    if db_note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note non trouvée"
        )
    
    tenant_id = db_note.tenant_id
    
    try:
        # Supprimer la note
        await db.delete(db_note)
        await db.commit()
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(tenant_id, "notes*")
        
        return None
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la suppression d'une note: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la suppression de la note"
        )


@router.get("/audit/notes", response_model=List[AuditNoteSchema], status_code=status.HTTP_200_OK)
@tenant_aware_cache(expire=300)
async def get_notes_audit_history(
    request: Request,
    note_id: Optional[int] = Query(None, description="Filtrer par ID de note spécifique"),
    date_debut: Optional[datetime] = Query(None, description="Date de début pour filtrer l'historique"),
    date_fin: Optional[datetime] = Query(None, description="Date de fin pour filtrer l'historique"),
    user_id: Optional[int] = Query(None, description="Filtrer par l'ID de l'utilisateur ayant effectué la modification"),
    skip: int = Query(0, ge=0, description="Nombre d'enregistrements à sauter (pagination)"),
    limit: int = Query(100, ge=1, le=500, description="Nombre maximum d'enregistrements à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """Récupère l'historique des modifications de notes avec filtres optionnels.
    Accessible uniquement par le directeur des études et les rôles supérieurs."""
    
    # SÉCURITÉ CRITIQUE: Filtrage multi-tenant obligatoire
    # Construire la requête de base avec filtrage tenant
    query = select(AuditNoteModel)
    query = add_tenant_filter(query, AuditNoteModel, request)
    
    # Appliquer les filtres si fournis
    if note_id is not None:
        query = query.filter(AuditNoteModel.note_id == note_id)
    
    if date_debut is not None:
        query = query.filter(AuditNoteModel.modifie_le >= date_debut)
    
    if date_fin is not None:
        query = query.filter(AuditNoteModel.modifie_le <= date_fin)
    
    if user_id is not None:
        query = query.filter(AuditNoteModel.modifie_par_id == user_id)
    
    # Ordonner par date de modification (plus récente d'abord)
    query = query.order_by(AuditNoteModel.modifie_le.desc())
    
    # Pagination
    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    audit_entries = result.scalars().all()
    
    return audit_entries
