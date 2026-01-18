"""Endpoints de monitoring pour le service d'authentification"""

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone
import logging

from ..db.session import get_db
from ..models.user import JetonActualisation
from ..core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/active-users", summary="Compte le nombre d'utilisateurs actifs")
async def get_active_users(db: AsyncSession = Depends(get_db)):
    """
    Compte les utilisateurs uniques possédant un jeton d'actualisation valide.
    Considéré comme 'actif' toute session non expirée et non révoquée.
    """
    try:
        now = datetime.now(timezone.utc)
        # Supprimer le timezone pour la comparaison si la DB n'en a pas (naive datetime)
        # SQLAlchemy gère généralement cela selon le type de colonne

        stmt = select(
            func.count(func.distinct(JetonActualisation.utilisateur_id))
        ).where(
            JetonActualisation.est_revoque == False, JetonActualisation.expire_le > now
        )
        result = await db.execute(stmt)
        count = result.scalar() or 0

        return {
            "active_users": count,
            "timestamp": now.isoformat(),
            "service": "auth-service",
        }
    except Exception as e:
        logger.error(f"Erreur comptage utilisateurs actifs: {str(e)}")
        # Retourner 0 au lieu de planter pour le monitoring
        return {"active_users": 0, "error": str(e)}
