"""
Endpoints de reporting et analytics pour le pilotage scolaire.
Dashboards KPIs, statistiques consolidées, exports.
"""

from typing import Optional
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Path
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_async_db
from app.dependencies import security
from app.models.eleve import Eleve
from app.models.ecole import Classe
from app.models.discipline import (
    Presence,
    RegistrePresence,
    IncidentDisciplinaire,
    TypeStatutPresence,
)

router = APIRouter(
    prefix="/{ecole_id}/rapports",
    tags=["Rapports & Analytics"],
)


@router.get("/dashboard")
async def get_dashboard_ecole(
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes"])
    ),
):
    """
    Dashboard KPIs global de l'école.

    Retourne :
    - Effectifs totaux et par niveau
    - Taux d'assiduité global
    - Nombre d'incidents disciplinaires du mois
    - Statistiques financières (si comptabilité disponible)
    """
    # 1. Effectifs
    query_effectifs = select(func.count(Eleve.id)).where(
        Eleve.ecole_id == ecole_id, Eleve.statut == "actif"
    )
    result_effectifs = await db.execute(query_effectifs)
    total_eleves = result_effectifs.scalar() or 0

    # 2. Classes actives
    query_classes = select(func.count(Classe.id)).where(
        Classe.ecole_id == ecole_id, Classe.est_archivee == False
    )
    result_classes = await db.execute(query_classes)
    total_classes = result_classes.scalar() or 0

    # 3. Taux d'assiduité du mois en cours
    start_of_month = datetime.now().replace(day=1, hour=0, minute=0, second=0)

    query_presences_mois = (
        select(Presence)
        .join(RegistrePresence)
        .where(
            RegistrePresence.tenant_id == str(ecole_id),
            RegistrePresence.date >= start_of_month.date(),
        )
    )
    result_presences = await db.execute(query_presences_mois)
    presences_mois = result_presences.scalars().all()

    total_presences = len(presences_mois)
    presents = len(
        [p for p in presences_mois if p.statut == TypeStatutPresence.PRESENT]
    )
    taux_assiduite = (presents / total_presences * 100) if total_presences > 0 else 0.0

    # 4. Incidents disciplinaires du mois
    query_incidents = select(func.count(IncidentDisciplinaire.id)).where(
        IncidentDisciplinaire.school_id == ecole_id,
        IncidentDisciplinaire.date_incident >= start_of_month,
    )
    result_incidents = await db.execute(query_incidents)
    total_incidents = result_incidents.scalar() or 0

    return {
        "ecole_id": ecole_id,
        "periode": {
            "mois": start_of_month.strftime("%B %Y"),
            "debut": start_of_month.date(),
            "fin": datetime.now().date(),
        },
        "effectifs": {
            "total_eleves": total_eleves,
            "total_classes": total_classes,
            "moyenne_eleves_par_classe": (
                round(total_eleves / total_classes, 1) if total_classes > 0 else 0
            ),
        },
        "assiduite": {
            "total_enregistrements": total_presences,
            "presents": presents,
            "taux_assiduite": round(taux_assiduite, 2),
        },
        "discipline": {"incidents_mois": total_incidents},
    }


@router.get("/tendances")
async def get_tendances_ecole(
    ecole_id: int = Path(..., description="ID de l'école"),
    mois: int = Query(6, description="Nombre de mois à analyser"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes"])
    ),
):
    """
    Évolution des indicateurs clés sur plusieurs mois (courbes de tendance).
    """
    date_debut = datetime.now() - timedelta(days=mois * 30)

    # Calculer les stats mois par mois
    tendances = []

    for i in range(mois):
        month_start = (datetime.now() - timedelta(days=(mois - i) * 30)).replace(day=1)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(
            days=1
        )

        # Présences du mois
        query_presences = (
            select(Presence)
            .join(RegistrePresence)
            .where(
                RegistrePresence.tenant_id == str(ecole_id),
                RegistrePresence.date >= month_start.date(),
                RegistrePresence.date <= month_end.date(),
            )
        )
        result = await db.execute(query_presences)
        presences_mois = result.scalars().all()

        total = len(presences_mois)
        presents = len(
            [p for p in presences_mois if p.statut == TypeStatutPresence.PRESENT]
        )
        taux = (presents / total * 100) if total > 0 else 0.0

        tendances.append(
            {
                "mois": month_start.strftime("%Y-%m"),
                "label": month_start.strftime("%B"),
                "taux_assiduite": round(taux, 2),
                "total_enregistrements": total,
            }
        )

    return {
        "ecole_id": ecole_id,
        "periode_analysee": f"{mois} mois",
        "tendances": tendances,
    }


@router.get("/classes/comparatif")
async def get_comparatif_classes(
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes"])
    ),
):
    """
    Comparaison des classes (taux d'assiduité, incidents, effectifs).
    """
    # Récupérer toutes les classes actives
    query_classes = select(Classe).where(
        Classe.ecole_id == ecole_id, Classe.est_archivee == False
    )
    result_classes = await db.execute(query_classes)
    classes = result_classes.scalars().all()

    comparatif = []

    for classe in classes:
        # Effectif
        query_effectif = (
            select(func.count(Eleve.id))
            .join(Eleve.classes)
            .where(Classe.id == classe.id)
        )
        result_effectif = await db.execute(query_effectif)
        effectif = result_effectif.scalar() or 0

        # Taux d'assiduité (dernier mois)
        start_month = datetime.now().replace(day=1)
        query_presences = (
            select(Presence)
            .join(RegistrePresence)
            .where(
                RegistrePresence.classe_id == classe.id,
                RegistrePresence.date >= start_month.date(),
            )
        )
        result_presences = await db.execute(query_presences)
        presences = result_presences.scalars().all()

        total = len(presences)
        presents = len([p for p in presences if p.statut == TypeStatutPresence.PRESENT])
        taux_assiduite = (presents / total * 100) if total > 0 else 0.0

        comparatif.append(
            {
                "classe_id": classe.id,
                "classe_nom": classe.nom,
                "niveau": classe.niveau,
                "effectif": effectif,
                "taux_assiduite": round(taux_assiduite, 2),
                "capacite": classe.capacite,
                "taux_remplissage": (
                    round((effectif / classe.capacite * 100), 1)
                    if classe.capacite
                    else 0
                ),
            }
        )

    # Trier par taux d'assiduité décroissant
    comparatif.sort(key=lambda x: x["taux_assiduite"], reverse=True)

    return {
        "ecole_id": ecole_id,
        "total_classes": len(comparatif),
        "comparatif": comparatif,
    }
