"""API pour la vérification du statut de paiement des élèves"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, or_
from typing import Dict, Any
from datetime import datetime

from ..db.database import get_async_session, get_tenant_id
from ..models.comptabilite import FactureEleve as FactureEleveModel
from ..models.comptabilite import StatutPaiement
from ..utils.auth import acces_statut_factures
from ..utils.security import sanitize_input

router = APIRouter()

@router.get("/eleve/{eleve_id}/est-en-regle", response_model=Dict[str, Any])
async def verifier_eleve_en_regle(
    eleve_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_statut_factures())
):
    """
    Vérifie si un élève est en règle avec ses frais scolaires
    Retourne un booléen indiquant si l'élève est en règle et des informations supplémentaires
    """
    # Vérifier s'il existe des factures non payées
    sanitized_eleve_id = sanitize_input(eleve_id)
    
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.eleve_id == sanitized_eleve_id,
            FactureEleveModel.tenant_id == tenant_id,
            or_(
                FactureEleveModel.statut == StatutPaiement.EN_ATTENTE,
                FactureEleveModel.statut == StatutPaiement.PARTIEL
            )
        )
    )
    
    result = await session.execute(query)
    factures_non_payees = result.scalars().all()
    
    est_en_regle = len(factures_non_payees) == 0
    
    # Préparer la réponse
    response = {
        "est_en_regle": est_en_regle,
        "nombre_factures_non_payees": len(factures_non_payees),
        "derniere_verification": datetime.utcnow().isoformat()
    }
    
    # Si des factures non payées existent, ajouter des informations
    if not est_en_regle:
        response["factures"] = [
            {
                "id": facture.id,
                "numero_facture": facture.numero_facture,
                "montant_total": facture.montant_total,
                "montant_restant": facture.montant_restant,
                "date_echeance": facture.date_echeance.isoformat() if facture.date_echeance else None
            }
            for facture in factures_non_payees[:5]  # Limiter à 5 factures max pour éviter des réponses trop grandes
        ]
    
    return response

@router.get("/classe/{classe_id}/eleves-en-regle", response_model=Dict[str, Any])
async def liste_eleves_en_regle_par_classe(
    classe_id: int,
    session: AsyncSession = Depends(get_async_session),
    tenant_id: str = Depends(get_tenant_id),
    current_user: dict = Depends(acces_statut_factures())
):
    """
    Retourne la liste des élèves d'une classe avec leur statut de paiement
    Utile pour les titulaires et directeurs des études
    """
    sanitized_classe_id = sanitize_input(classe_id)
    
    # Cette requête est simplifiée. Dans une implémentation réelle,
    # il faudrait d'abord récupérer tous les élèves de la classe,
    # puis leurs statuts de paiement respectifs.
    
    # Exemple simplifié : on récupère toutes les factures de la classe
    query = select(FactureEleveModel).where(
        and_(
            FactureEleveModel.classe_id == sanitized_classe_id,
            FactureEleveModel.tenant_id == tenant_id
        )
    )
    
    result = await session.execute(query)
    factures = result.scalars().all()
    
    # Regrouper par élève
    eleves_status = {}
    for facture in factures:
        if facture.eleve_id not in eleves_status:
            eleves_status[facture.eleve_id] = {
                "eleve_id": facture.eleve_id,
                "en_regle": True,  # Par défaut, supposons que l'élève est en règle
                "factures_non_payees": 0
            }
        
        # Si la facture n'est pas complètement payée, l'élève n'est pas en règle
        if facture.statut in [StatutPaiement.EN_ATTENTE, StatutPaiement.PARTIEL]:
            eleves_status[facture.eleve_id]["en_regle"] = False
            eleves_status[facture.eleve_id]["factures_non_payees"] += 1
    
    return {
        "classe_id": classe_id,
        "nombre_total_eleves": len(eleves_status),
        "eleves_en_regle": sum(1 for status in eleves_status.values() if status["en_regle"]),
        "eleves_non_en_regle": sum(1 for status in eleves_status.values() if not status["en_regle"]),
        "details_eleves": list(eleves_status.values())
    }
