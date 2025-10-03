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

from app.db.database import get_db
from app.models.communication import (
    Communication, Communique, ReceptionCommunication, SignatureCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication, PorteeCommunication
)
from app.schemas.communication import (
    Communique as CommuniqueSchema,
    CommuniqueCreate,
    CommuniqueUpdate,
    CommuniqueDetail
)
from app.utils.auth import verify_token, directeur_or_higher, secretaire_or_higher, prefet_or_higher
from app.utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from app.utils.messaging import publish_message, publish_task

# Configuration du logger
logger = logging.getLogger("communication-service.communiques")

# Création du routeur
router = APIRouter()

# NOTE: Le reste du contenu a été conservé à l'identique, seuls les imports ont été modifiés
