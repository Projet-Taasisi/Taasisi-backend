"""
API endpoints pour l'interface Parent.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_async_db
from app.dependencies import security
from app.models.eleve import Eleve
from app.models.ecole import Classe
from app.models.discipline import Presence, TypeStatutPresence
from app.schemas.eleve import Eleve as EleveSchema

router = APIRouter(
    prefix="/parent",
    tags=["Interface Parent"],
)


@router.get("/enfants", response_model=List[EleveSchema])
async def get_parent_children(
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(["parent", "admin"])),
):
    """
    Récupère la liste des enfants liés au parent connecté.
    La liaison se fait via le numéro de téléphone ou l'ID utilisateur.
    """
    # Dans un scénario réel, on utiliserait current_user['phone'] ou current_user['sub']
    # Pour l'instant on simule une recherche large
    user_id = current_user.get("sub")
    phone = current_user.get("phone_number")

    query = select(Eleve).where(
        (Eleve.user_id_parent == user_id) | (Eleve.telephone_parent == phone)
    )
    result = await db.execute(query)
    enfants = result.scalars().all()

    if not enfants:
        return []

    return enfants


@router.get("/enfants/{eleve_id}/summary")
async def get_child_summary(
    eleve_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(["parent", "admin"])),
):
    """
    Récupère un résumé de la situation de l'enfant (absences récentes, notes).
    """
    # Vérifier que c'est bien l'enfant du parent (sécurité)
    # TODO: Ajouter vérification de propriété

    # 1. Absences du mois
    from datetime import datetime

    start_of_month = datetime.now().replace(day=1, hour=0, minute=0, second=0)

    query_absences = select(Presence).where(
        Presence.eleve_id == eleve_id,
        Presence.statut.in_([TypeStatutPresence.ABSENT, TypeStatutPresence.RETARD]),
        Presence.est_justifie == False,
    )
    res_absences = await db.execute(query_absences)
    absences = res_absences.scalars().all()

    # 2. Informations de classe
    query = (
        select(Eleve).options(selectinload(Eleve.classes)).where(Eleve.id == eleve_id)
    )
    res_eleve = await db.execute(query)
    eleve = res_eleve.scalar_one_or_none()

    if not eleve:
        raise HTTPException(status_code=404, detail="Élève non trouvé")

    return {
        "eleve": eleve.nom + " " + eleve.prenom,
        "classe": eleve.classes[0].nom if eleve.classes else "Non affecté",
        "absences_non_justifiees": len(absences),
        "derniere_presence": absences[0].registre.date if absences else None,
        "message_alerte": "Trop d'absences !" if len(absences) > 3 else None,
    }


# Endpoints enrichis pour l'interface Parent
import httpx
import os


@router.get("/enfants/{eleve_id}/notes")
async def get_child_notes(
    eleve_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(["parent", "admin"])),
):
    """Récupère les notes récentes d'un enfant (appel evaluation-service)."""
    evaluation_url = os.getenv("EVALUATION_SERVICE_URL", "http://localhost:8004")
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{evaluation_url}/api/grades/student/{eleve_id}", timeout=10.0
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            return {"error": "Service d'évaluation indisponible", "notes": []}


@router.get("/enfants/{eleve_id}/bulletins")
async def get_child_bulletins(
    eleve_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(["parent", "admin"])),
):
    """Récupère les bulletins disponibles (appel evaluation-service)."""
    evaluation_url = os.getenv("EVALUATION_SERVICE_URL", "http://localhost:8004")
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{evaluation_url}/api/bulletins/student/{eleve_id}", timeout=10.0
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            return {"error": "Service d'évaluation indisponible", "bulletins": []}


@router.get("/factures")
async def get_parent_invoices(
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(security.require_role_in_school(["parent", "admin"])),
):
    """Récupère toutes les factures des enfants (appel comptabilite-service)."""
    user_id = current_user.get("sub")
    phone = current_user.get("phone_number")

    # Récupérer les enfants
    query = select(Eleve).where(
        (Eleve.user_id_parent == user_id) | (Eleve.telephone_parent == phone)
    )
    result = await db.execute(query)
    enfants = result.scalars().all()

    if not enfants:
        return []

    comptabilite_url = os.getenv("COMPTABILITE_SERVICE_URL", "http://localhost:8007")
    all_invoices = []

    async with httpx.AsyncClient() as client:
        for enfant in enfants:
            try:
                response = await client.get(
                    f"{comptabilite_url}/api/factures?eleve_id={enfant.id}",
                    timeout=10.0,
                )
                if response.status_code == 200:
                    invoices = response.json()
                    for invoice in invoices:
                        invoice["eleve_nom"] = f"{enfant.prenom} {enfant.nom}"
                    all_invoices.extend(invoices)
            except httpx.HTTPError:
                continue  # Ignore errors for individual students

    return all_invoices
