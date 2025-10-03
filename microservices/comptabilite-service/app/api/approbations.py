"""
API pour la gestion des demandes d'approbation
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, or_, func, desc
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import logging

from app.db.database import get_async_session
from app.models.approbations import DemandeApprobation as DemandeApprobationModel
from app.models.approbations import JournalApprobations
from app.schemas.approbations import (
    DemandeApprobation,
    DemandeApprobationCreate,
    DemandeApprobationUpdate,
    JournalApprobation,
    PageDemandesApprobation,
    StatistiquesApprobations
)
from app.utils.auth import get_current_user, get_tenant_id
from app.utils.permissions import (
    autorisation_operationnel,
    ACCES_COMPLET,
    ACCES_LECTURE,
    peut_approuver_demande,
    verifier_position_hierarchique
)
from app.utils.security import audit_operation, log_security_event
from app.utils.notifications import (
    envoyer_notification,
    creer_notification_approbation_requise,
    creer_notification_approbation_traitee,
    creer_notification_rappel_approbation
)

router = APIRouter()

@router.post("/", response_model=DemandeApprobation)
async def creer_demande_approbation(
    demande: DemandeApprobationCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(get_current_user)
):
    """
    Crée une nouvelle demande d'approbation
    """
    # Vérifier l'accès à la ressource concernée
    await autorisation_operationnel(
        demande.entite_type, 
        ACCES_LECTURE,
        verification_approbation=False
    )(None, current_user)
    
    # Créer la demande
    nouvelle_demande = DemandeApprobationModel(
        demandeur_id=current_user["id"],
        approbateur_role=demande.type_operation.split("_")[0] if "_" in demande.type_operation else "prefet",
        type_operation=demande.type_operation,
        entite_type=demande.entite_type,
        entite_id=demande.entite_id,
        details=demande.details,
        statut="en_attente",
        tenant_id=tenant_id
    )
    
    session.add(nouvelle_demande)
    await session.commit()
    await session.refresh(nouvelle_demande)
    
    # Enregistrer dans le journal
    journal = JournalApprobations(
        demande_id=nouvelle_demande.id,
        utilisateur_id=current_user["id"],
        action="creation",
        details={"initiateur": current_user.get("username")},
        tenant_id=tenant_id
    )
    session.add(journal)
    await session.commit()
    
    # Enregistrer l'événement de sécurité
    log_security_event(
        "APPROVAL_REQUEST_CREATED",
        {
            "demande_id": nouvelle_demande.id,
            "demandeur_id": current_user["id"],
            "demandeur_username": current_user.get("username", "inconnu"),
            "type_operation": demande.type_operation,
            "entite_type": demande.entite_type,
            "entite_id": demande.entite_id
        },
        "INFO"
    )
    
    # Créer et envoyer une notification aux approbateurs en tâche de fond
    try:
        # Récupérer le titre de l'entité si disponible dans les détails
        titre_entite = None
        if demande.details and "titre" in demande.details:
            titre_entite = demande.details["titre"]
        elif demande.details and "nom" in demande.details:
            titre_entite = demande.details["nom"]
        elif demande.details and "reference" in demande.details:
            titre_entite = demande.details["reference"]
            
        # Créer la notification pour les approbateurs
        notification = creer_notification_approbation_requise(
            demande_id=nouvelle_demande.id,
            demandeur_id=current_user["id"],
            approbateur_role=nouvelle_demande.approbateur_role,
            type_operation=demande.type_operation,
            entite_type=demande.entite_type,
            entite_id=demande.entite_id,
            titre_entite=titre_entite,
            details=demande.details,
            tenant_id=tenant_id
        )
        
        # Envoyer la notification en tâche de fond
        background_tasks.add_task(
            envoyer_notification,
            notification,
            current_user.get("token")
        )
    except Exception as e:
        # Ne pas faire échouer la création de la demande si la notification échoue
        # Mais journaliser l'erreur
        log_security_event(
            "NOTIFICATION_FAILURE",
            {
                "demande_id": nouvelle_demande.id,
                "error": str(e)
            },
            "ERROR"
        )
    
    return nouvelle_demande

@router.get("/", response_model=PageDemandesApprobation)
async def lister_demandes_approbation(
    statut: Optional[str] = None,
    type_operation: Optional[str] = None,
    approbateur_role: Optional[str] = None,
    creees_depuis: Optional[int] = None,  # en jours
    page: int = Query(1, ge=1),
    taille_page: int = Query(10, ge=1, le=100),
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(get_current_user)
):
    """
    Liste les demandes d'approbation
    """
    # Vérifier l'accès aux demandes d'approbation
    roles = current_user.get("roles", [])
    
    # Construire les conditions de la requête
    conditions = [DemandeApprobationModel.tenant_id == tenant_id]
    
    # Filtrer par statut si spécifié
    if statut:
        conditions.append(DemandeApprobationModel.statut == statut)
    
    # Filtrer par type d'opération si spécifié
    if type_operation:
        conditions.append(DemandeApprobationModel.type_operation == type_operation)
    
    # Filtrer par rôle d'approbateur si spécifié
    if approbateur_role:
        conditions.append(DemandeApprobationModel.approbateur_role == approbateur_role)
    
    # Filtrer par date de création si spécifié
    if creees_depuis:
        date_limite = datetime.utcnow() - timedelta(days=creees_depuis)
        conditions.append(DemandeApprobationModel.date_creation >= date_limite)
    
    # Les utilisateurs ne voient que leurs propres demandes ou celles qu'ils peuvent approuver
    roles_approbation = []
    for role in roles:
        if role in ["prefet", "directeur", "comptable"]:
            roles_approbation.append(role)
    
    # Si l'utilisateur a un rôle d'approbateur, il peut voir les demandes correspondantes
    if roles_approbation:
        conditions.append(
            or_(
                DemandeApprobationModel.demandeur_id == current_user["id"],
                DemandeApprobationModel.approbateur_role.in_(roles_approbation)
            )
        )
    else:
        # Sinon, il ne voit que ses propres demandes
        conditions.append(DemandeApprobationModel.demandeur_id == current_user["id"])
    
    # Calculer le total des demandes
    query_count = select(func.count()).select_from(DemandeApprobationModel).where(and_(*conditions))
    total = await session.execute(query_count)
    total_demandes = total.scalar() or 0
    
    # Calculer l'offset
    offset = (page - 1) * taille_page
    
    # Récupérer les demandes pour la page demandée
    query = select(DemandeApprobationModel).where(
        and_(*conditions)
    ).order_by(
        desc(DemandeApprobationModel.date_creation)
    ).offset(offset).limit(taille_page)
    
    result = await session.execute(query)
    demandes = result.scalars().all()
    
    # Calculer le nombre total de pages
    pages_totales = (total_demandes + taille_page - 1) // taille_page
    
    return PageDemandesApprobation(
        items=demandes,
        total=total_demandes,
        page=page,
        taille_page=taille_page,
        pages_totales=pages_totales
    )

@router.get("/{demande_id}", response_model=DemandeApprobation)
async def recuperer_demande_approbation(
    demande_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(get_current_user)
):
    """
    Récupère une demande d'approbation par son ID
    """
    # Récupérer la demande
    query = select(DemandeApprobationModel).where(
        and_(
            DemandeApprobationModel.id == demande_id,
            DemandeApprobationModel.tenant_id == tenant_id
        )
    )
    result = await session.execute(query)
    demande = result.scalars().first()
    
    if not demande:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Demande d'approbation {demande_id} non trouvée"
        )
    
    # Vérifier si l'utilisateur peut voir cette demande
    roles = current_user.get("roles", [])
    est_demandeur = demande.demandeur_id == current_user["id"]
    peut_approuver = any(role == demande.approbateur_role or verifier_position_hierarchique(role, demande.approbateur_role) for role in roles)
    
    if not (est_demandeur or peut_approuver):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas accès à cette demande d'approbation"
        )
    
    return demande

@router.put("/{demande_id}", response_model=DemandeApprobation)
async def traiter_demande_approbation(
    demande_id: int,
    demande_update: DemandeApprobationUpdate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(get_current_user)
):
    """
    Traite une demande d'approbation (approuver/rejeter)
    """
    # Récupérer la demande
    query = select(DemandeApprobationModel).where(
        and_(
            DemandeApprobationModel.id == demande_id,
            DemandeApprobationModel.tenant_id == tenant_id
        )
    )
    result = await session.execute(query)
    demande = result.scalars().first()
    
    if not demande:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Demande d'approbation {demande_id} non trouvée"
        )
    
    # Vérifier si la demande est déjà traitée
    if demande.statut != "en_attente":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La demande a déjà été {demande.statut}"
        )
    
    # Vérifier si l'utilisateur peut traiter cette demande
    roles = current_user.get("roles", [])
    peut_approuver = any(role == demande.approbateur_role or verifier_position_hierarchique(role, demande.approbateur_role) for role in roles)
    
    if not peut_approuver:
        # Enregistrer la tentative non autorisée
        log_security_event(
            "UNAUTHORIZED_APPROVAL_ATTEMPT",
            {
                "demande_id": demande_id,
                "utilisateur_id": current_user["id"],
                "roles_utilisateur": roles,
                "role_requis": demande.approbateur_role
            },
            "WARNING"
        )
        
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Vous n'avez pas le rôle nécessaire ({demande.approbateur_role}) pour traiter cette demande"
        )
    
    # Valider les données de mise à jour
    if not demande_update.statut or demande_update.statut not in ["approuvee", "rejetee"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le statut doit être 'approuvee' ou 'rejetee'"
        )
    
    # Si rejet, vérifier qu'une raison est fournie
    if demande_update.statut == "rejetee" and not demande_update.raison_rejet:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une raison doit être fournie pour le rejet de la demande"
        )
    
    # Mettre à jour la demande
    demande.statut = demande_update.statut
    demande.raison_rejet = demande_update.raison_rejet
    demande.approbateur_id = current_user["id"]
    demande.date_traitement = datetime.utcnow()
    demande.date_modification = datetime.utcnow()
    
    await session.commit()
    await session.refresh(demande)
    
    # Enregistrer dans le journal
    action = "approbation" if demande_update.statut == "approuvee" else "rejet"
    journal = JournalApprobations(
        demande_id=demande.id,
        utilisateur_id=current_user["id"],
        action=action,
        details={
            "approbateur": current_user.get("username"),
            "raison_rejet": demande_update.raison_rejet if demande_update.statut == "rejetee" else None
        },
        tenant_id=tenant_id
    )
    session.add(journal)
    await session.commit()
    
    # Enregistrer l'événement de sécurité
    log_security_event(
        f"APPROVAL_REQUEST_{action.upper()}",
        {
            "demande_id": demande.id,
            "approbateur_id": current_user["id"],
            "approbateur_username": current_user.get("username", "inconnu"),
            "type_operation": demande.type_operation,
            "entite_type": demande.entite_type,
            "entite_id": demande.entite_id,
            "raison_rejet": demande_update.raison_rejet if demande_update.statut == "rejetee" else None
        },
        "INFO"
    )
    
    # Audit de l'opération
    audit_operation(
        action,
        "demande_approbation",
        demande.id,
        current_user["id"],
        tenant_id
    )
    
    # Envoyer une notification au demandeur pour l'informer du traitement de sa demande
    try:
        # Créer la notification pour le demandeur
        notification = creer_notification_approbation_traitee(
            demande_id=demande.id,
            demandeur_id=demande.demandeur_id,
            approbateur_id=current_user["id"],
            approbateur_role=demande.approbateur_role,
            type_operation=demande.type_operation,
            entite_type=demande.entite_type,
            statut=demande_update.statut,
            raison_rejet=demande_update.raison_rejet,
            tenant_id=tenant_id
        )
        
        # Envoyer la notification en tâche de fond
        background_tasks.add_task(
            envoyer_notification,
            notification,
            current_user.get("token")
        )
    except Exception as e:
        # Ne pas faire échouer le traitement de la demande si la notification échoue
        # Mais journaliser l'erreur
        log_security_event(
            "NOTIFICATION_FAILURE",
            {
                "demande_id": demande.id,
                "error": str(e)
            },
            "ERROR"
        )
    
    return demande

@router.get("/statistiques", response_model=StatistiquesApprobations)
async def obtenir_statistiques_approbations(
    periode_jours: Optional[int] = Query(30, ge=1, le=365),
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtient des statistiques sur les demandes d'approbation
    """
    # Vérifier l'accès aux statistiques
    roles = current_user.get("roles", [])
    access_granted = any(role in ["prefet", "directeur", "comptable"] for role in roles)
    
    if not access_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous n'avez pas accès aux statistiques des demandes d'approbation"
        )
    
    # Définir la période
    date_limite = datetime.utcnow() - timedelta(days=periode_jours)
    
    # Compter le total des demandes
    query_total = select(func.count()).select_from(DemandeApprobationModel).where(
        and_(
            DemandeApprobationModel.tenant_id == tenant_id,
            DemandeApprobationModel.date_creation >= date_limite
        )
    )
    total = await session.execute(query_total)
    total_demandes = total.scalar() or 0
    
    # Compter par statut
    statuts = {}
    for statut in ["en_attente", "approuvee", "rejetee"]:
        query_statut = select(func.count()).select_from(DemandeApprobationModel).where(
            and_(
                DemandeApprobationModel.tenant_id == tenant_id,
                DemandeApprobationModel.statut == statut,
                DemandeApprobationModel.date_creation >= date_limite
            )
        )
        result = await session.execute(query_statut)
        statuts[statut] = result.scalar() or 0
    
    # Compter par type d'opération
    query_types = select(
        DemandeApprobationModel.type_operation,
        func.count()
    ).where(
        and_(
            DemandeApprobationModel.tenant_id == tenant_id,
            DemandeApprobationModel.date_creation >= date_limite
        )
    ).group_by(DemandeApprobationModel.type_operation)
    
    result_types = await session.execute(query_types)
    par_type = {type_op: count for type_op, count in result_types}
    
    # Calculer le temps moyen de traitement pour les demandes traitées
    query_temps = select(
        func.avg(
            func.extract('epoch', DemandeApprobationModel.date_traitement) - 
            func.extract('epoch', DemandeApprobationModel.date_creation)
        )
    ).where(
        and_(
            DemandeApprobationModel.tenant_id == tenant_id,
            DemandeApprobationModel.date_creation >= date_limite,
            DemandeApprobationModel.date_traitement.isnot(None)
        )
    )
    
    result_temps = await session.execute(query_temps)
    temps_moyen_secondes = result_temps.scalar()
    temps_moyen_heures = temps_moyen_secondes / 3600 if temps_moyen_secondes else None
    
    return StatistiquesApprobations(
        total=total_demandes,
        en_attente=statuts.get("en_attente", 0),
        approuvees=statuts.get("approuvee", 0),
        rejetees=statuts.get("rejetee", 0),
        par_type_operation=par_type,
        temps_moyen_traitement_heures=temps_moyen_heures
    )
