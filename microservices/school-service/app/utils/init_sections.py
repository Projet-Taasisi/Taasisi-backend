"""
Utilitaire pour initialiser les sections d'une école.
"""

import logging
from typing import Any, Dict, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from ..models.ecole import Ecole, SectionEcole

logger = logging.getLogger(__name__)

# Sections par défaut pour le système éducatif congolais
DEFAULT_SECTIONS = [
    {"code": "SCIENTIFIQUE", "nom": "Scientifique"},
    {"code": "LITTERAIRE", "nom": "Littéraire"},
    {"code": "PEDAGOGIQUE", "nom": "Pédagogique"},
    {"code": "COMMERCIALE", "nom": "Commerciale"},
    {"code": "SOCIALE", "nom": "Sociale"},
    {"code": "TECHNIQUE", "nom": "Technique"},
    {"code": "NUTRITION", "nom": "Nutrition"},
    {"code": "MECANIQUE", "nom": "Mécanique"},
    {"code": "INFORMATIQUE", "nom": "Informatique"},
    {"code": "ELECTRONIQUE", "nom": "Électronique"},
]


async def init_sections_for_school(
    db: AsyncSession,
    ecole_id: int,
    sections: List[Dict[str, Any]] = None,
) -> List[SectionEcole]:
    """
    Initialise les sections pour une école spécifique de manière asynchrone.

    Args:
        db: Session de base de données asynchrone.
        ecole_id: ID de l'école.
        sections: Liste de sections à créer (utilise les sections par défaut
            si None).

    Returns:
        Liste des sections créées.
    """
    stmt_ecole = select(Ecole).filter(
        Ecole.id == ecole_id, Ecole.est_supprime.is_(False)
    )
    result_ecole = await db.execute(stmt_ecole)
    if not result_ecole.scalars().first():
        logger.error("École avec ID %d non trouvée", ecole_id)
        return []

    sections_to_create = sections or DEFAULT_SECTIONS

    stmt_existing = select(SectionEcole.code).where(
        SectionEcole.ecole_id == ecole_id
    )
    result_existing = await db.execute(stmt_existing)
    existing_codes = set(result_existing.scalars().all())

    created_sections = []
    for section_data in sections_to_create:
        if section_data["code"] not in existing_codes:
            section = SectionEcole(
                ecole_id=ecole_id,
                code=section_data["code"],
                nom=section_data["nom"],
                description=section_data.get("description"),
                est_active=section_data.get("est_active", True),
            )
            db.add(section)
            created_sections.append(section)
            logger.info(
                "Section '%s' créée pour l'école %d",
                section_data["nom"],
                ecole_id,
            )
        else:
            logger.info(
                "Section avec code '%s' existe déjà pour l'école %d",
                section_data["code"],
                ecole_id,
            )

    if created_sections:
        await db.commit()

    return created_sections
