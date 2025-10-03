"""API endpoints pour la gestion du processus de validation des notes.

Ce module implémente le flux de travail complet de validation des notes:
- Soumission par l'enseignant
- Vérification par le titulaire de classe
- Validation finale par le directeur des études

Il gère également les demandes de modification post-clôture, avec 
justification et processus d'approbation.
"""
import logging
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from sqlalchemy import select

from app.db.database import get_async_db
from app.models.evaluation import ValidationNote, Evaluation, Periode, StatutPeriode, Note
from app.models.validation import DemandeModificationNote
from app.schemas.evaluation import (
    ValidationNote as ValidationNoteSchema,
    ValidationNoteCreate,
    ValidationNoteUpdate
)
from app.schemas.validation import (
    DemandeModificationNoteCreate,
    DemandeModificationNoteUpdate,
    DemandeModificationNoteResponse,
    StatutDemandeModification
)
from app.utils.auth import (
    verify_token, 
    enseignant_or_higher, 
    titulaire_or_higher, 
    directeur_etudes_or_higher
)
from app.utils.points_security import (
    check_note_modification_allowed, 
    check_student_payment_status
)
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from app.utils.notifications import (
    notify_demande_modification_created, 
    notify_demande_modification_processed
)
from app.utils.messaging import publish_message, publish_task

# Import des services métier (nouvelle couche)
from app.services.validation_service import (
    get_modification_requests,
    create_modification_request,
    get_modification_request_by_id,
    process_modification_request
)

# Configuration du logger
logger = logging.getLogger("evaluation-service.validations")

# Création du routeur - pas de préfixe car il sera ajouté dans base.py
router = APIRouter()


@router.get("/demandes-modification", response_model=List[DemandeModificationNoteResponse])
@tenant_aware_cache(expire=300)
async def lister_demandes_modification(
    statut: Optional[StatutDemandeModification] = Query(
        None, description="Filtrer par statut"
    ),
    initiateur_id: Optional[int] = Query(
        None, description="Filtrer par initiateur"
    ),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(
        100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"
    ),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """Récupère la liste des demandes de modification.

    Accessible à tous les utilisateurs authentifiés, mais filtré selon le rôle.
    Les résultats sont mis en cache pour améliorer les performances.
    """
    try:
        # Récupérer les informations de l'utilisateur pour le filtrage
        user_id = token.get("user_id")
        user_roles = token.get("roles", [])

        # Déléguer à la couche service pour obtenir les demandes
        demandes = await get_modification_requests(
            db=db,
            statut=statut,
            initiateur_id=initiateur_id,
            user_id=user_id,
            user_roles=user_roles,
            skip=skip,
            limit=limit
        )

        return demandes
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des demandes: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la récupération des demandes de modification"
        )
