"""
API endpoints pour les fiches élève complètes (pour directeurs/admin).
"""

from typing import List, Optional
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
import httpx
import os

from app.db.database import get_async_db
from app.dependencies import security
from app.models.eleve import Eleve
from app.models.discipline import Presence, IncidentDisciplinaire, TypeStatutPresence
from app.models.ecole import Classe

router = APIRouter(
    prefix="/fiches-eleves",
    tags=["Fiches Élève"],
)


@router.get("/{eleve_id}")
async def get_fiche_complete_eleve(
    eleve_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes", "secretaire"])
    ),
):
    """
    Récupère la fiche complète d'un élève (académique, disciplinaire, financier).

    Agrège les données de plusieurs sources :
    - Informations personnelles (school-service)
    - Présences et discipline (school-service)
    - Notes et résultats (evaluation-service via HTTP)
    - Situation financière (comptabilite-service via HTTP)
    """
    # 1. Informations de base de l'élève
    query = (
        select(Eleve).options(selectinload(Eleve.classes)).where(Eleve.id == eleve_id)
    )

    result = await db.execute(query)
    eleve = result.scalar_one_or_none()

    if not eleve:
        raise HTTPException(status_code=404, detail="Élève non trouvé")

    # 2. Statistiques de présence (année en cours)
    start_year = datetime.now().replace(month=9, day=1)
    if datetime.now().month < 9:
        start_year = start_year.replace(year=start_year.year - 1)

    presences_query = (
        select(Presence)
        .where(Presence.eleve_id == eleve_id)
        .join(Presence.registre)
        .where(Presence.registre.has(date >= start_year.date()))
    )

    presences_result = await db.execute(presences_query)
    presences = presences_result.scalars().all()

    total_jours = len(presences)
    presents = len([p for p in presences if p.statut == TypeStatutPresence.PRESENT])
    absents = len(
        [
            p
            for p in presences
            if p.statut
            in [TypeStatutPresence.ABSENT, TypeStatutPresence.ABSENT_JUSTIFIE]
        ]
    )
    retards = len(
        [
            p
            for p in presences
            if p.statut
            in [TypeStatutPresence.RETARD, TypeStatutPresence.RETARD_JUSTIFIE]
        ]
    )

    taux_assiduite = (presents / total_jours * 100) if total_jours > 0 else 0.0

    # 3. Incidents disciplinaires
    incidents_query = (
        select(IncidentDisciplinaire)
        .where(IncidentDisciplinaire.eleve_id == eleve_id)
        .order_by(IncidentDisciplinaire.date_incident.desc())
        .limit(5)
    )

    incidents_result = await db.execute(incidents_query)
    incidents_recents = incidents_result.scalars().all()

    # 4. Appel au service d'évaluation pour les notes
    evaluation_url = os.getenv("EVALUATION_SERVICE_URL", "http://localhost:8004")
    notes_data = {"moyenne_generale": None, "notes_recentes": []}

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{evaluation_url}/api/grades/student/{eleve_id}", timeout=10.0
            )
            if response.status_code == 200:
                notes_data = response.json()
        except httpx.HTTPError:
            pass  # Notes non disponibles

    # 5. Appel au service de comptabilité pour la situation financière
    comptabilite_url = os.getenv("COMPTABILITE_SERVICE_URL", "http://localhost:8007")
    situation_financiere = {"solde": 0, "factures_impayees": 0}

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{comptabilite_url}/api/factures?eleve_id={eleve_id}", timeout=10.0
            )
            if response.status_code == 200:
                factures = response.json()
                situation_financiere = {
                    "solde": sum(f.get("montant_restant", 0) for f in factures),
                    "factures_impayees": len(
                        [f for f in factures if not f.get("est_payee", False)]
                    ),
                }
        except httpx.HTTPError:
            pass  # Données financières non disponibles

    # 6. Construire la fiche complète
    return {
        "identite": {
            "id": eleve.id,
            "nom": eleve.nom,
            "prenom": eleve.prenom,
            "date_naissance": eleve.date_naissance,
            "lieu_naissance": eleve.lieu_naissance,
            "sexe": eleve.sexe,
            "numero_matricule": eleve.numero_matricule,
        },
        "scolarite": {
            "classe_actuelle": eleve.classes[0].nom if eleve.classes else "Non affecté",
            "annee_entree": eleve.annee_entree,
            "statut": eleve.statut,
        },
        "contacts": {
            "telephone_pere": eleve.telephone_pere,
            "telephone_mere": eleve.telephone_mere,
            "telephone_parent": eleve.telephone_parent,
            "email_parent": eleve.email_parent,
            "adresse": eleve.adresse,
        },
        "assiduite": {
            "total_jours": total_jours,
            "presents": presents,
            "absents": absents,
            "retards": retards,
            "taux_assiduite": round(taux_assiduite, 2),
        },
        "discipline": {
            "incidents_recents": [
                {
                    "id": i.id,
                    "date": i.date_incident,
                    "type": i.type_incident,
                    "gravite": i.gravite,
                    "description": i.description[:100] if i.description else None,
                }
                for i in incidents_recents
            ],
            "total_incidents": len(incidents_recents),
        },
        "academique": notes_data,
        "financier": situation_financiere,
    }


@router.get("/{eleve_id}/historique-presences")
async def get_historique_presences(
    eleve_id: int,
    date_debut: Optional[date] = Query(None),
    date_fin: Optional[date] = Query(None),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes", "enseignant"])
    ),
):
    """
    Historique détaillé des présences d'un élève avec justificatifs.
    """
    if not date_debut:
        date_debut = (datetime.now() - timedelta(days=30)).date()
    if not date_fin:
        date_fin = datetime.now().date()

    query = (
        select(Presence)
        .where(Presence.eleve_id == eleve_id)
        .join(Presence.registre)
        .where(
            Presence.registre.has(date >= date_debut),
            Presence.registre.has(date <= date_fin),
        )
        .order_by(Presence.registre.has(date.desc()))
    )

    result = await db.execute(query)
    presences = result.scalars().all()

    return {
        "eleve_id": eleve_id,
        "periode": {"debut": date_debut, "fin": date_fin},
        "presences": [
            {
                "date": p.registre.date,
                "statut": (
                    p.statut.value if hasattr(p.statut, "value") else str(p.statut)
                ),
                "est_justifiee": p.est_justifiee,
                "motif_justification": p.motif_justification,
                "piece_jointe_url": p.piece_jointe_url,
                "heure_arrivee": p.heure_arrivee,
            }
            for p in presences
        ],
    }


@router.get("/{eleve_id}/progression")
async def get_progression_notes(
    eleve_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(["admin", "directeur_etudes", "enseignant"])
    ),
):
    """
    Évolution des notes de l'élève par matière sur l'année.
    Appel au service d'évaluation.
    """
    evaluation_url = os.getenv("EVALUATION_SERVICE_URL", "http://localhost:8004")

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{evaluation_url}/api/grades/student/{eleve_id}/progression",
                timeout=10.0,
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=503, detail=f"Service d'évaluation indisponible: {str(e)}"
            )
