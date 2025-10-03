"""
API pour la gestion des paiements
"""
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update, delete, and_, func
from typing import List, Optional, Dict, Any
from datetime import datetime, date
import os
import logging

# Utiliser asyncio pour les opérations asynchrones
import asyncio

from ..db.database import get_async_session
from ..models.comptabilite import (
    Paiement as PaiementModel,
    FactureEleve as FactureEleveModel,
    JournalFinancier as JournalFinancierModel,
    StatutPaiement
)
from ..schemas.comptabilite import (
    Paiement,
    PaiementCreate,
    PaiementUpdate
)
from ..utils.auth import (
    get_current_user,
    get_tenant_id,
    is_comptable
)
from ..utils.security import detect_financial_fraud, log_security_event

router = APIRouter()

# URL du service de communication pour les notifications
COMMUNICATION_SERVICE_URL = os.getenv(
    "COMMUNICATION_SERVICE_URL", 
    "http://localhost:8003/api/notifications"
)

# Logger
logger = logging.getLogger("comptabilite-service")

async def notifier_parent_paiement(
    paiement_id: int,
    facture_id: int,
    tenant_id: str,
    type_notification: str = "paiement_recu"
):
    """
    Envoie une notification au parent concernant un paiement
    """
    try:
        # Dans une implémentation réelle, nous utiliserions un service HTTP comme httpx
        # Mais pour éviter les dépendances externes, nous simulons la notification
        logger.info(f"Notification envoyée pour le paiement {paiement_id} de la facture {facture_id}")
        
        # Simuler un délai réseau
        await asyncio.sleep(0.1)
        
        # Données qui seraient normalement envoyées
        notification_data = {
            "destinataire_id": None,  # À remplacer par l'ID du parent
            "destinataire_type": "parent",
            "type_notification": type_notification,
            "titre": "Paiement enregistré",
            "contenu": f"Votre paiement pour la facture #{facture_id} a été enregistré.",
            "lien": f"/factures/{facture_id}",
            "tenant_id": tenant_id
        }
        
        # Log des données pour débogage
        logger.debug(f"Données de notification: {notification_data}")
        
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de la notification: {e}")

async def mettre_a_jour_statut_facture(session: AsyncSession, facture_id: int, tenant_id: str):
    """
    Met à jour le statut d'une facture en fonction des paiements effectués
    """
    # Récupérer la facture
    query_facture = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.id == facture_id,
            FactureEleveModel.tenant_id == tenant_id
        )
    )
    result = await session.execute(query_facture)
    facture = result.scalars().first()
    
    if not facture:
        logger.error(f"Facture {facture_id} non trouvée pour mise à jour du statut")
        return
    
    # Calculer le total des paiements
    query_paiements = select(func.sum(PaiementModel.montant)).where(
        and_(
            PaiementModel.facture_id == facture_id,
            PaiementModel.tenant_id == tenant_id
        )
    )
    result = await session.execute(query_paiements)
    total_paye = result.scalar() or 0
    
    # Mettre à jour le montant payé et le montant restant
    montant_restant = facture.montant_total - total_paye
    
    # Déterminer le nouveau statut
    nouveau_statut = StatutPaiement.EN_ATTENTE
    
    if total_paye >= facture.montant_total:
        nouveau_statut = StatutPaiement.COMPLETE
    elif total_paye > 0:
        nouveau_statut = StatutPaiement.PARTIEL
    
    # Mettre à jour la facture
    await session.execute(
        update(FactureEleveModel)
        .where(
            and_(
                FactureEleveModel.id == facture_id,
                FactureEleveModel.tenant_id == tenant_id
            )
        )
        .values(
            montant_paye=total_paye,
            montant_restant=montant_restant,
            statut=nouveau_statut,
            date_modification=datetime.utcnow()
        )
    )
    
    await session.commit()

async def enregistrer_journal_financier(session: AsyncSession, paiement: PaiementModel, tenant_id: str, utilisateur_id: int):
    """
    Enregistre une entrée dans le journal financier pour le paiement
    """
    journal = JournalFinancierModel(
        date_operation=datetime.utcnow(),
        type_operation="paiement",
        montant=paiement.montant,
        description=f"Paiement de {paiement.montant} pour la facture #{paiement.facture_id}",
        entite_type="paiement",
        entite_id=paiement.id,
        utilisateur_id=utilisateur_id,
        tenant_id=tenant_id
    )
    
    session.add(journal)
    await session.commit()

@router.post("/", response_model=Paiement, status_code=status.HTTP_201_CREATED)
async def create_paiement(
    paiement_create: PaiementCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Crée un nouveau paiement
    """
    # Vérifier que la facture existe
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.id == paiement_create.facture_id,
            FactureEleveModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    facture = result.scalars().first()
    
    if not facture:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Facture {paiement_create.facture_id} non trouvée"
        )
    
    # Vérifier les fraudes potentielles
    # Récupérer l'historique des opérations récentes pour analyse
    query_historique = select(JournalFinancierModel).where(
        and_(
            JournalFinancierModel.utilisateur_id == current_user["id"],
            JournalFinancierModel.tenant_id == tenant_id
        )
    ).order_by(JournalFinancierModel.date_operation.desc()).limit(20)
    
    result = await session.execute(query_historique)
    historique_operations = result.scalars().all()
    
    # Convertir l'historique en format utilisable par la fonction de détection
    historique_formatte = [
        {
            "timestamp": op.date_operation.isoformat(),
            "type_operation": op.type_operation,
            "montant": op.montant,
            "entity_id": op.entite_id
        } for op in historique_operations
    ]
    
    # Détecter les fraudes potentielles
    is_suspicious, reason = detect_financial_fraud(
        operation_type="creation_paiement",
        amount=paiement_create.montant,
        user_id=str(current_user["id"]),
        entity_type="paiement",
        entity_id=None,  # Pas encore créé
        previous_operations=historique_formatte,
        tenant_id=tenant_id
    )
    
    if is_suspicious:
        # Enregistrer l'alerte mais continuer le traitement (on pourrait aussi bloquer selon la politique)
        log_security_event(
            "SUSPICIOUS_PAYMENT_ATTEMPT",
            {
                "montant": paiement_create.montant,
                "methode_paiement": paiement_create.methode_paiement,
                "facture_id": paiement_create.facture_id,
                "utilisateur_id": current_user["id"],
                "reason": reason
            },
            "WARNING"
        )
    
    # Créer le paiement
    nouveau_paiement = PaiementModel(
        date_paiement=paiement_create.date_paiement,
        montant=paiement_create.montant,
        methode_paiement=paiement_create.methode_paiement,
        reference_transaction=paiement_create.reference_transaction,
        notes=paiement_create.notes,
        facture_id=paiement_create.facture_id,
        utilisateur_id=current_user["id"],
        tenant_id=tenant_id,
        validation_securite=not is_suspicious  # Marquer comme nécessitant une validation si suspect
    )
    
    session.add(nouveau_paiement)
    await session.commit()
    await session.refresh(nouveau_paiement)
    
    # Enregistrer l'opération dans le journal financier
    await enregistrer_journal_financier(session, nouveau_paiement, tenant_id, current_user["id"])
    
    # Mettre à jour le statut de la facture
    await mettre_a_jour_statut_facture(session, paiement_create.facture_id, tenant_id)
    
    # Notifier le parent en arrière-plan
    background_tasks.add_task(
        notifier_parent_paiement,
        nouveau_paiement.id,
        paiement_create.facture_id,
        tenant_id
    )
    
    return nouveau_paiement

@router.get("/", response_model=List[Paiement])
async def get_paiements(
    facture_id: Optional[int] = None,
    date_debut: Optional[date] = None,
    date_fin: Optional[date] = None,
    methode_paiement: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère la liste des paiements selon différents critères
    """
    query = select(PaiementModel).where(
        PaiementModel.tenant_id == tenant_id
    )
    
    if facture_id:
        query = query.where(PaiementModel.facture_id == facture_id)
    
    if date_debut:
        query = query.where(PaiementModel.date_paiement >= date_debut)
    
    if date_fin:
        query = query.where(PaiementModel.date_paiement <= date_fin)
    
    if methode_paiement:
        query = query.where(PaiementModel.methode_paiement == methode_paiement)
    
    query = query.offset(skip).limit(limit)
    result = await session.execute(query)
    paiements = result.scalars().all()
    
    return paiements

@router.get("/{paiement_id}", response_model=Paiement)
async def get_paiement(
    paiement_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère un paiement par son ID
    """
    query = select(PaiementModel).where(
        and_(
            PaiementModel.id == paiement_id,
            PaiementModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    paiement = result.scalars().first()
    
    if not paiement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paiement {paiement_id} non trouvé"
        )
    
    return paiement

@router.put("/{paiement_id}", response_model=Paiement)
async def update_paiement(
    paiement_id: int,
    paiement_update: PaiementUpdate,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Met à jour un paiement
    """
    # Vérifier si le paiement existe
    query = select(PaiementModel).where(
        and_(
            PaiementModel.id == paiement_id,
            PaiementModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    paiement = result.scalars().first()
    
    if not paiement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paiement {paiement_id} non trouvé"
        )
    
    # Mettre à jour les champs
    update_data = paiement_update.dict(exclude_unset=True)
    
    # Si le montant est modifié, vérifier le montant total de la facture
    if "montant" in update_data and update_data["montant"] != paiement.montant:
        facture_id = paiement.facture_id
        query_facture = select(FactureEleveModel).where(
            and_(
                FactureEleveModel.id == facture_id,
                FactureEleveModel.tenant_id == tenant_id
            )
        )
        result = await session.execute(query_facture)
        facture = result.scalars().first()
        
        if not facture:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Facture {facture_id} non trouvée"
            )
        
        # Calculer le nouveau montant restant
        difference_montant = update_data["montant"] - paiement.montant
        nouveau_montant_restant = facture.montant_restant - difference_montant
        
        if nouveau_montant_restant < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Le montant du paiement ne peut pas être supérieur au montant total de la facture"
            )
        
        # Vérifier les fraudes potentielles si le montant est modifié
        # Récupérer l'historique des opérations récentes pour analyse
        query_historique = select(JournalFinancierModel).where(
            and_(
                JournalFinancierModel.utilisateur_id == current_user["id"],
                JournalFinancierModel.tenant_id == tenant_id
            )
        ).order_by(JournalFinancierModel.date_operation.desc()).limit(20)
        
        result = await session.execute(query_historique)
        historique_operations = result.scalars().all()
        
        # Convertir l'historique en format utilisable par la fonction de détection
        historique_formatte = [
            {
                "timestamp": op.date_operation.isoformat(),
                "type_operation": op.type_operation,
                "montant": op.montant,
                "entity_id": op.entite_id
            } for op in historique_operations
        ]
        
        # Détecter les fraudes potentielles
        is_suspicious, reason = detect_financial_fraud(
            operation_type="modification_paiement",
            amount=update_data["montant"],
            user_id=str(current_user["id"]),
            entity_type="paiement",
            entity_id=paiement_id,
            previous_operations=historique_formatte,
            tenant_id=tenant_id
        )
        
        if is_suspicious:
            # Enregistrer l'alerte mais continuer le traitement
            log_security_event(
                "SUSPICIOUS_PAYMENT_MODIFICATION",
                {
                    "paiement_id": paiement_id,
                    "montant_original": paiement.montant,
                    "nouveau_montant": update_data["montant"],
                    "difference": difference_montant,
                    "facture_id": paiement.facture_id,
                    "utilisateur_id": current_user["id"],
                    "reason": reason
                },
                "WARNING"
            )
            
            # Marquer comme nécessitant une validation
            update_data["validation_securite"] = False
    
    # Mettre à jour le paiement
    for key, value in update_data.items():
        setattr(paiement, key, value)
    
    paiement.date_modification = datetime.utcnow()
    
    await session.commit()
    await session.refresh(paiement)
    
    # Mettre à jour le statut de la facture si le montant a été modifié
    if "montant" in update_data:
        await mettre_a_jour_statut_facture(session, paiement.facture_id, tenant_id)
        
        # Enregistrer dans le journal financier
        journal = JournalFinancierModel(
            date_operation=datetime.utcnow(),
            type_operation="modification_paiement",
            montant=paiement.montant,
            description=f"Modification du paiement #{paiement_id} pour la facture #{paiement.facture_id}",
            entite_type="paiement",
            entite_id=paiement_id,
            utilisateur_id=current_user["id"],
            tenant_id=tenant_id
        )
        
        session.add(journal)
        await session.commit()
    
    return paiement

@router.delete("/{paiement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_paiement(
    paiement_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Supprime un paiement
    """
    # Vérifier si le paiement existe
    query = select(PaiementModel).where(
        and_(
            PaiementModel.id == paiement_id,
            PaiementModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    paiement = result.scalars().first()
    
    if not paiement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paiement {paiement_id} non trouvé"
        )
    
    # Vérifier les fraudes potentielles lors de la suppression
    # Récupérer l'historique des opérations récentes pour analyse
    query_historique = select(JournalFinancierModel).where(
        and_(
            JournalFinancierModel.utilisateur_id == current_user["id"],
            JournalFinancierModel.tenant_id == tenant_id
        )
    ).order_by(JournalFinancierModel.date_operation.desc()).limit(20)
    
    result = await session.execute(query_historique)
    historique_operations = result.scalars().all()
    
    # Convertir l'historique en format utilisable par la fonction de détection
    historique_formatte = [
        {
            "timestamp": op.date_operation.isoformat(),
            "type_operation": op.type_operation,
            "montant": op.montant,
            "entity_id": op.entite_id
        } for op in historique_operations
    ]
    
    # Détecter les fraudes potentielles
    is_suspicious, reason = detect_financial_fraud(
        operation_type="suppression_paiement",
        amount=paiement.montant,
        user_id=str(current_user["id"]),
        entity_type="paiement",
        entity_id=paiement_id,
        previous_operations=historique_formatte,
        tenant_id=tenant_id
    )
    
    if is_suspicious:
        # Enregistrer l'alerte mais continuer le traitement
        log_security_event(
            "SUSPICIOUS_PAYMENT_DELETION",
            {
                "paiement_id": paiement_id,
                "montant": paiement.montant,
                "facture_id": paiement.facture_id,
                "utilisateur_id": current_user["id"],
                "reason": reason
            },
            "CRITICAL"  # Suppression est considérée comme plus critique
        )
    
    # Enregistrer dans le journal financier avant suppression
    journal = JournalFinancierModel(
        date_operation=datetime.utcnow(),
        type_operation="annulation_paiement",
        montant=paiement.montant,
        description=f"Annulation du paiement #{paiement_id} pour la facture #{paiement.facture_id}",
        entite_type="paiement",
        entite_id=paiement_id,
        utilisateur_id=current_user["id"],
        tenant_id=tenant_id,
        detection_fraude=is_suspicious  # Indiquer si une fraude potentielle a été détectée
    )
    
    session.add(journal)
    await session.commit()
    
    # Supprimer le paiement
    await session.execute(
        delete(PaiementModel)
        .where(
            and_(
                PaiementModel.id == paiement_id,
                PaiementModel.tenant_id == tenant_id
            )
        )
    )
    
    await session.commit()
    
    # Mettre à jour le statut de la facture
    await mettre_a_jour_statut_facture(session, paiement.facture_id, tenant_id)
    
    return None

@router.get("/statistiques", response_model=Dict[str, Any])
async def get_statistiques_paiements(
    date_debut: Optional[date] = None,
    date_fin: Optional[date] = None,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(is_comptable)
):
    """
    Récupère des statistiques sur les paiements
    """
    # Construire la base de la requête
    conditions = [PaiementModel.tenant_id == tenant_id]
    
    if date_debut:
        conditions.append(PaiementModel.date_paiement >= date_debut)
    
    if date_fin:
        conditions.append(PaiementModel.date_paiement <= date_fin)
    
    # Nombre total de paiements
    query_count = select(func.count(PaiementModel.id)).where(and_(*conditions))
    result = await session.execute(query_count)
    total_paiements = result.scalar() or 0
    
    # Montant total des paiements
    query_montant = select(func.sum(PaiementModel.montant)).where(and_(*conditions))
    result = await session.execute(query_montant)
    montant_total = result.scalar() or 0
    
    # Statistiques par méthode de paiement
    statistiques_par_methode = {}
    query_methodes = select(
        PaiementModel.methode_paiement,
        func.count(PaiementModel.id),
        func.sum(PaiementModel.montant)
    ).where(
        and_(*conditions)
    ).group_by(
        PaiementModel.methode_paiement
    )
    
    result = await session.execute(query_methodes)
    for methode, count, montant in result:
        statistiques_par_methode[methode] = {
            "nombre": count,
            "montant": montant
        }
    
    # Statistiques par date
    if date_debut and date_fin:
        statistiques_par_date = {}
        query_dates = select(
            PaiementModel.date_paiement,
            func.count(PaiementModel.id),
            func.sum(PaiementModel.montant)
        ).where(
            and_(*conditions)
        ).group_by(
            PaiementModel.date_paiement
        )
        
        result = await session.execute(query_dates)
        for date_p, count, montant in result:
            statistiques_par_date[str(date_p)] = {
                "nombre": count,
                "montant": montant
            }
    else:
        statistiques_par_date = None
    
    return {
        "total_paiements": total_paiements,
        "montant_total": montant_total,
        "statistiques_par_methode": statistiques_par_methode,
        "statistiques_par_date": statistiques_par_date
    }
