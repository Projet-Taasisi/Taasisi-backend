"""
API pour la gestion des factures élèves
"""
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func, update, and_, or_
from typing import List, Optional, Dict, Any
from datetime import datetime, date
import httpx
import os
import logging

from ..db.database import get_async_session, get_tenant_id
from ..models.comptabilite import FactureEleve as FactureEleveModel
from ..models.comptabilite import Paiement as PaiementModel
from ..models.comptabilite import JournalFinancier as JournalModel
from ..models.comptabilite import LigneFacture as LigneFactureModel
from ..models.comptabilite import CategorieFrais as CategorieFraisModel
from ..models.comptabilite import StatutPaiement
from ..models.comptabilite import ParametrageComptabilite as ParametrageComptabiliteModel

from ..schemas.comptabilite import (
    FactureEleve,
    FactureEleveCreate,
    FactureEleveUpdate,
    FactureEleveList,
    StatistiquesFacturation,
    PeriodeDateRange,
    LigneFacture,
    LigneFactureCreate
)

from ..utils.auth import acces_complet_factures, acces_lecture_factures, acces_stats_factures, acces_statut_factures
from ..utils.security import sanitize_input, audit_operation, log_security_event, rate_limit

router = APIRouter()

# URL du service de communication pour les notifications
COMMUNICATION_SERVICE_URL = os.getenv(
    "COMMUNICATION_SERVICE_URL", 
    "http://localhost:8003/api/notifications"
)

# Logger
logger = logging.getLogger("comptabilite-service")

async def generer_numero_facture(session: AsyncSession, tenant_id: str) -> str:
    """
    Génère un numéro de facture unique basé sur les paramètres de comptabilité
    """
    # Récupérer les paramètres de comptabilité
    query = select(ParametrageComptabiliteModel).where(
        ParametrageComptabiliteModel.tenant_id == tenant_id
    )
    result = await session.execute(query)
    parametrage = result.scalars().first()
    
    if not parametrage:
        # Utiliser des valeurs par défaut si aucun paramétrage n'est trouvé
        prefixe = "FAC-"
        prochain_numero = 1
    else:
        prefixe = parametrage.prefixe_facture
        prochain_numero = parametrage.prochain_numero_facture
    
    # Générer le numéro de facture
    annee = datetime.now().year
    numero_facture = f"{prefixe}{annee}-{prochain_numero:06d}"
    
    # Mettre à jour le prochain numéro de facture
    if parametrage:
        await session.execute(
            update(ParametrageComptabiliteModel)
            .where(ParametrageComptabiliteModel.id == parametrage.id)
            .values(prochain_numero_facture=prochain_numero + 1)
        )
        await session.commit()
    
    return numero_facture

async def notifier_parent_facture(
    facture_id: int,
    tenant_id: str,
    type_notification: str = "facture_creee"
):
    """
    Envoie une notification au parent concernant une facture
    """
    try:
        async with httpx.AsyncClient() as client:
            # Récupérer les informations du parent depuis le service utilisateur
            # Dans une implémentation complète, il faudrait récupérer ces informations
            
            # Envoyer la notification
            await client.post(
                COMMUNICATION_SERVICE_URL,
                json={
                    "destinataire_id": None,  # À remplacer par l'ID du parent
                    "destinataire_type": "parent",
                    "type_notification": type_notification,
                    "titre": "Nouvelle facture disponible",
                    "contenu": f"Une nouvelle facture a été émise pour votre enfant. Référence: {facture_id}",
                    "lien": f"/factures/{facture_id}",
                    "tenant_id": tenant_id
                }
            )
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de la notification: {e}")

@router.post("/", response_model=FactureEleve, status_code=status.HTTP_201_CREATED)
async def create_facture(
    facture_create: FactureEleveCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_complet_factures())
):
    """
    Crée une nouvelle facture pour un élève
    """
    # Générer un numéro de facture unique
    numero_facture = await generer_numero_facture(session, tenant_id)
    
    # Calculer le montant total de la facture
    montant_total = sum(ligne.montant_total for ligne in facture_create.lignes_facture)
    
    # Créer la facture
    db_facture = FactureEleveModel(
        numero_facture=numero_facture,
        eleve_id=facture_create.eleve_id,
        annee_scolaire=facture_create.annee_scolaire,
        classe_id=facture_create.classe_id,
        date_emission=facture_create.date_emission,
        date_echeance=facture_create.date_echeance,
        montant_total=montant_total,
        montant_paye=0.0,
        montant_restant=montant_total,
        statut=StatutPaiement.EN_ATTENTE,
        payeur_nom=facture_create.payeur_nom,
        payeur_email=facture_create.payeur_email,
        payeur_telephone=facture_create.payeur_telephone,
        instructions=facture_create.instructions,
        commentaires_internes=facture_create.commentaires_internes,
        createur_id=current_user["id"],
        tenant_id=tenant_id
    )
    
    session.add(db_facture)
    await session.commit()
    await session.refresh(db_facture)
    
    # Créer les lignes de facture
    for ligne in facture_create.lignes_facture:
        db_ligne = LigneFactureModel(
            facture_id=db_facture.id,
            configuration_frais_id=ligne.configuration_frais_id,
            description=ligne.description,
            montant=ligne.montant,
            quantite=ligne.quantite,
            montant_total=ligne.montant_total,
            remise_pourcentage=ligne.remise_pourcentage,
            montant_remise=ligne.montant_remise,
            tenant_id=tenant_id
        )
        session.add(db_ligne)
    
    await session.commit()
    await session.refresh(db_facture)
    
    # Planifier l'envoi de la notification au parent
    background_tasks.add_task(
        notifier_parent_facture,
        db_facture.id,
        tenant_id,
        "facture_creee"
    )
    
    # Récupérer la facture complète avec ses lignes
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.id == db_facture.id,
            FactureEleveModel.tenant_id == tenant_id
        )
    ).options(
        # Charger les relations
        # Note: SQLAlchemy 2.0 a changé la façon de charger les relations dans les requêtes asynchrones
        # En pratique, vous utiliseriez selectinload ou joinedload
    )
    
    result = await session.execute(query)
    facture = result.scalars().first()
    
    return facture

@router.get("/", response_model=List[FactureEleve])
async def get_factures(
    eleve_id: Optional[int] = None,
    annee_scolaire: Optional[str] = None,
    classe_id: Optional[int] = None,
    statut: Optional[str] = None,
    date_debut: Optional[date] = None,
    date_fin: Optional[date] = None,
    skip: int = 0,
    limit: int = 100,
    request: Request = None,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_lecture_factures())
):
    """
    Récupère la liste des factures selon différents critères
    """
    query = select(FactureEleveModel).where(
        FactureEleveModel.tenant_id == tenant_id
    )
    
    if eleve_id:
        query = query.where(FactureEleveModel.eleve_id == eleve_id)
    
    if annee_scolaire:
        query = query.where(FactureEleveModel.annee_scolaire == annee_scolaire)
    
    if classe_id:
        query = query.where(FactureEleveModel.classe_id == classe_id)
    
    if statut:
        query = query.where(FactureEleveModel.statut == statut)
    
    if date_debut:
        query = query.where(FactureEleveModel.date_emission >= date_debut)
    
    if date_fin:
        query = query.where(FactureEleveModel.date_emission <= date_fin)
    
    query = query.offset(skip).limit(limit)
    result = await session.execute(query)
    factures = result.scalars().all()
    
    return factures

@router.get("/{facture_id}", response_model=FactureEleve)
async def get_facture(
    facture_id: int,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_lecture_factures())
):
    """
    Récupère une facture par son ID
    """
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.id == facture_id,
            FactureEleveModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    facture = result.scalars().first()
    
    if not facture:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Facture {facture_id} non trouvée"
        )
    
    return facture

@router.put("/{facture_id}", response_model=FactureEleve)
async def update_facture(
    facture_id: int,
    facture_update: FactureEleveUpdate,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_complet_factures())
):
    """
    Met à jour une facture
    """
    # Vérifier si la facture existe
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.id == facture_id,
            FactureEleveModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    facture = result.scalars().first()
    
    if not facture:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Facture {facture_id} non trouvée"
        )
    
    # Mettre à jour les champs modifiables
    update_data = facture_update.dict(exclude_unset=True)
    update_data["date_modification"] = datetime.utcnow()
    
    await session.execute(
        update(FactureEleveModel)
        .where(
            and_(
                FactureEleveModel.id == facture_id,
                FactureEleveModel.tenant_id == tenant_id
            )
        )
        .values(**update_data)
    )
    
    await session.commit()
    
    # Récupérer la facture mise à jour
    result = await session.execute(query)
    updated_facture = result.scalars().first()
    
    return updated_facture

@router.get("/eleve/{eleve_id}/non-payees", response_model=List[FactureEleve])
async def get_factures_non_payees_eleve(
    eleve_id: int,
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_lecture_factures())
):
    """
    Récupère toutes les factures non payées pour un élève spécifique
    """
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.eleve_id == eleve_id,
            FactureEleveModel.tenant_id == tenant_id,
            or_(
                FactureEleveModel.statut == StatutPaiement.EN_ATTENTE,
                FactureEleveModel.statut == StatutPaiement.PARTIEL
            )
        )
    )
    
    result = await session.execute(query)
    factures = result.scalars().all()
    
    return factures

@router.get("/statistiques", response_model=Dict[str, Any])
async def get_statistiques_factures(
    request: Request,
    annee_scolaire: Optional[str] = None,
    classe_id: Optional[int] = None,
    date_debut: Optional[date] = None,
    date_fin: Optional[date] = None,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_stats_factures())
):
    """
    Récupère des statistiques sur les factures et les paiements
    """
    # Construire la base de la requête
    conditions = [FactureEleveModel.tenant_id == tenant_id]
    
    if annee_scolaire:
        conditions.append(FactureEleveModel.annee_scolaire == annee_scolaire)
    
    if classe_id:
        conditions.append(FactureEleveModel.classe_id == classe_id)
    
    if date_debut:
        conditions.append(FactureEleveModel.date_emission >= date_debut)
    
    if date_fin:
        conditions.append(FactureEleveModel.date_emission <= date_fin)
    
    # Nombre total de factures
    query_count = select(func.count(FactureEleveModel.id)).where(and_(*conditions))
    result = await session.execute(query_count)
    total_factures = result.scalar()
    
    # Montant total facturé
    query_montant = select(func.sum(FactureEleveModel.montant_total)).where(and_(*conditions))
    result = await session.execute(query_montant)
    montant_total = result.scalar() or 0
    
    # Montant total payé
    query_paye = select(func.sum(FactureEleveModel.montant_paye)).where(and_(*conditions))
    result = await session.execute(query_paye)
    montant_paye = result.scalar() or 0
    
    # Montant total restant
    query_restant = select(func.sum(FactureEleveModel.montant_restant)).where(and_(*conditions))
    result = await session.execute(query_restant)
    montant_restant = result.scalar() or 0
    
    # Nombre de factures par statut
    statistiques_par_statut = {}
    for statut in StatutPaiement:
        query_statut = select(func.count(FactureEleveModel.id)).where(
            and_(FactureEleveModel.statut == statut, *conditions)
        )
        result = await session.execute(query_statut)
        statistiques_par_statut[statut] = result.scalar()
    
    # Calculer le taux de recouvrement
    taux_recouvrement = 0
    if montant_total > 0:
        taux_recouvrement = (montant_paye / montant_total) * 100
    
    return {
        "total_factures": total_factures,
        "montant_total": montant_total,
        "montant_paye": montant_paye,
        "montant_restant": montant_restant,
        "taux_recouvrement": taux_recouvrement,
        "statistiques_par_statut": statistiques_par_statut
    }
