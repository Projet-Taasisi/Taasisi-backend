"""
Utilitaire pour initialiser la structure hiérarchique des classes d'une école
"""

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from ..models.ecole import (
    AnneeScolaire,
    Classe,
    Ecole,
    NiveauScolaire,
    SectionEcole,
)

logger = logging.getLogger("school-service.init_classes")


async def get_or_create_sections(
    db: AsyncSession, ecole_id: int, section_codes: List[str]
) -> Dict[str, int]:
    """
    Récupère ou crée les sections nécessaires pour une école.
    """
    result = {}
    stmt = select(SectionEcole).filter(
        SectionEcole.ecole_id == ecole_id,
        SectionEcole.code.in_(section_codes),
    )
    existing_sections = (await db.execute(stmt)).scalars().all()

    for section in existing_sections:
        result[section.code] = section.id

    for code in section_codes:
        if code not in result:
            logger.warning(
                "Section avec code '%s' non trouvée pour l'école %d",
                code,
                ecole_id,
            )

    return result


async def create_class_structure(
    db: AsyncSession,
    ecole_id: int,
    annee_scolaire_id: int,
    section_ids: Dict[str, int] = None,
) -> List[Classe]:
    """
    Crée une structure hiérarchique complète de classes pour une année scolaire.
    """
    stmt_ecole = select(Ecole).filter(
        Ecole.id == ecole_id, Ecole.est_supprime.is_(False)
    )
    ecole = (await db.execute(stmt_ecole)).scalars().first()
    if not ecole:
        logger.error(f"École avec ID {ecole_id} non trouvée")
        return []

    stmt_annee = select(AnneeScolaire).filter(
        AnneeScolaire.id == annee_scolaire_id, AnneeScolaire.ecole_id == ecole_id
    )
    annee_scolaire = (await db.execute(stmt_annee)).scalars().first()
    if not annee_scolaire:
        logger.error(
            "Année scolaire avec ID %d non trouvée pour l'école %d",
            annee_scolaire_id,
            ecole_id,
        )
        return []

    if not section_ids:
        section_codes = [
            "SCIENTIFIQUE",
            "LITTERAIRE",
            "COMMERCIALE",
            "TECHNIQUE",
            "PEDAGOGIQUE",
        ]
        section_ids = await get_or_create_sections(db, ecole_id, section_codes)

    classes_to_create = []

    # Structure de classes (identique à la version synchrone)
    for lettre in ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]:
        classes_to_create.append(
            Classe(
                ecole_id=ecole_id,
                annee_scolaire_id=annee_scolaire_id,
                nom=f"7ème {lettre}",
                niveau=NiveauScolaire.SEPTIEME,
                lettre=lettre,
                est_finaliste=False,
                capacite=40,
            )
        )

    for lettre in ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]:
        classes_to_create.append(
            Classe(
                ecole_id=ecole_id,
                annee_scolaire_id=annee_scolaire_id,
                nom=f"8ème {lettre}",
                niveau=NiveauScolaire.HUITIEME,
                lettre=lettre,
                est_finaliste=False,
                capacite=40,
            )
        )

    for code, section_id in section_ids.items():
        for annee, niveau, est_finaliste in [
            ("1ère", NiveauScolaire.PREMIERE, False),
            ("2ème", NiveauScolaire.DEUXIEME, False),
            ("3ème", NiveauScolaire.TROISIEME, False),
            ("4ème", NiveauScolaire.QUATRIEME, True),
        ]:
            classes_to_create.append(
                Classe(
                    ecole_id=ecole_id,
                    annee_scolaire_id=annee_scolaire_id,
                    nom=f"{annee} {code.capitalize()}",
                    niveau=niveau,
                    section_id=section_id,
                    est_finaliste=est_finaliste,
                    capacite=35 if not est_finaliste else 30,
                )
            )

    if classes_to_create:
        db.add_all(classes_to_create)
        await db.commit()
        for classe in classes_to_create:
            await db.refresh(classe)
        logger.info(
            "%d classes créées pour l'école %d, année scolaire %d",
            len(classes_to_create),
            ecole_id,
            annee_scolaire_id,
        )

    return classes_to_create


async def get_class_structure_summary(
    db: AsyncSession, ecole_id: int, annee_scolaire_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Génère un résumé de la structure des classes existantes pour une école.
    """
    stmt = select(Classe).filter(Classe.ecole_id == ecole_id)
    if annee_scolaire_id:
        stmt = stmt.filter(Classe.annee_scolaire_id == annee_scolaire_id)

    classes = (await db.execute(stmt)).scalars().all()

    result = {
        "ecole_id": ecole_id,
        "annee_scolaire_id": annee_scolaire_id,
        "total_classes": len(classes),
        "niveaux": {
            "7ème": [],
            "8ème": [],
            "1ère": [],
            "2ème": [],
            "3ème": [],
            "4ème": [],
        },
        "sections": {},
        "finalistes": [],
    }

    section_ids = {c.section_id for c in classes if c.section_id is not None}
    if section_ids:
        stmt_sections = select(SectionEcole).filter(SectionEcole.id.in_(section_ids))
        sections = (await db.execute(stmt_sections)).scalars().all()
        section_map = {s.id: s.nom for s in sections}
    else:
        section_map = {}

    for classe in classes:
        niveau_str = classe.niveau.value
        result["niveaux"][niveau_str].append(
            {
                "id": classe.id,
                "nom": classe.nom,
                "lettre": classe.lettre,
                "section_id": classe.section_id,
                "section_nom": section_map.get(classe.section_id),
                "capacite": classe.capacite,
                "est_finaliste": classe.est_finaliste,
            }
        )

        if classe.section_id:
            section_nom = section_map.get(classe.section_id)
            if section_nom and section_nom not in result["sections"]:
                result["sections"][section_nom] = 0
            if section_nom:
                result["sections"][section_nom] += 1

        if classe.est_finaliste:
            result["finalistes"].append(
                {
                    "id": classe.id,
                    "nom": classe.nom,
                    "section_nom": section_map.get(classe.section_id),
                }
            )

    return result
