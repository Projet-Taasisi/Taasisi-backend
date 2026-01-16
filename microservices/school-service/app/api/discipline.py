"""
API endpoints pour la gestion de la discipline et de la présence.
"""

# Standard library imports
from datetime import date, datetime
from typing import List, Optional

# Third-party imports
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status, Response
from fastapi_cache import FastAPICache
from fastapi_cache.decorator import cache
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

# Local application imports
from app.dependencies import security
from app.db.database import get_async_db
from app.models.ecole import AnneeScolaire, Classe
from app.models.cours import CoursClasse as Cours, Horaire as HoraireCours
from app.models.eleve import Eleve
from app.models.classe_eleve import ClasseEleve
from app.models.discipline import (
    IncidentDisciplinaire,
    Presence,
    RegistrePresence,
    SanctionDisciplinaire as Sanction,
    TypeInfraction,
    TypeStatutPresence,
)
from app.schemas import discipline as schemas
from app.schemas.rapports_presence import (
    RapportPresenceClasse,
    RapportPresenceEcole,
    JustificationGroupeeRequest,
    JustificationGroupeeResponse,
)

router = APIRouter(
    prefix="/ecoles/{ecole_id}/discipline",
    tags=["Discipline & Présence"],
)

# --- Dépendances de sécurité granulaires ---

# Accès en lecture pour le personnel éducatif
ROLES_LECTURE = [
    "admin",
    "directeur_etudes",
    "directeur_discipline",
    "secretaire",
    "enseignant",
]
READ_ACCESS = Depends(security.require_role_in_school(ROLES_LECTURE))

# Accès pour la gestion des registres de présence
ROLES_GESTION_PRESENCE = ["admin", "directeur_etudes", "enseignant"]
PRESENCE_MANAGEMENT_ACCESS = Depends(
    security.require_role_in_school(ROLES_GESTION_PRESENCE)
)

# Accès pour la justification des absences/retards
ROLES_JUSTIFICATION_PRESENCE = [
    "admin",
    "directeur_etudes",
    "secretaire",
    "enseignant",
]
PRESENCE_JUSTIFICATION_ACCESS = Depends(
    security.require_role_in_school(ROLES_JUSTIFICATION_PRESENCE)
)

# Accès pour la gestion complète des incidents et sanctions
ROLES_GESTION_DISCIPLINE = ["admin", "directeur_etudes", "directeur_discipline"]
DISCIPLINE_MANAGEMENT_ACCESS = Depends(
    security.require_role_in_school(ROLES_GESTION_DISCIPLINE)
)

# ==============================================================================
# Endpoints pour RegistrePresence
# ==============================================================================


@router.post(
    "/registres-presence",
    response_model=schemas.RegistrePresence,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un nouveau registre de présence",
)
async def create_registre_presence(
    registre_data: schemas.RegistrePresenceQuotidienCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_MANAGEMENT_ACCESS,
):
    """Crée un nouveau registre de présence pour un cours à une date donnée."""
    createur_id = current_user["sub"]
    db_registre = RegistrePresence(
        **registre_data.dict(),
        school_id=ecole_id,
        created_by=createur_id,
    )
    db.add(db_registre)
    try:
        await db.commit()
        await db.refresh(db_registre)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un registre pour ce cours et cette date existe déjà.",
        )

    await FastAPICache.clear(namespace=f"registres_presence:{ecole_id}")
    return db_registre


@cache(namespace="registres_presence:{ecole_id}", expire=3600)
@router.get(
    "/registres-presence",
    response_model=List[schemas.RegistrePresence],
    summary="Lister les registres de présence",
)
async def get_all_registres_presence(
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """Liste tous les registres de présence pour une école."""
    query = (
        select(RegistrePresence)
        .where(RegistrePresence.school_id == ecole_id)
        .order_by(RegistrePresence.date_registre.desc())
    )
    result = await db.execute(query)
    return result.scalars().all()


@cache(namespace="registre_presence:{ecole_id}:{registre_id}", expire=3600)
@router.get(
    "/registres-presence/{registre_id}",
    response_model=schemas.RegistrePresence,
    summary="Récupérer un registre de présence par ID",
)
async def get_registre_presence(
    registre_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """Récupère un registre de présence spécifique par son ID."""
    query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.school_id == ecole_id
    )
    result = await db.execute(query)
    registre = result.scalars().first()
    if not registre:
        raise HTTPException(status_code=404, detail="Registre de présence non trouvé.")
    return registre


@router.put(
    "/registres-presence/{registre_id}",
    response_model=schemas.RegistrePresence,
    summary="Mettre à jour un registre de présence",
)
async def update_registre_presence(
    registre_id: int,
    registre_update_data: schemas.RegistrePresenceUpdate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_MANAGEMENT_ACCESS,
):
    """Met à jour les informations d'un registre de présence."""
    query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.school_id == ecole_id
    )
    result = await db.execute(query)
    db_registre = result.scalars().first()

    if not db_registre:
        raise HTTPException(status_code=404, detail="Registre de présence non trouvé.")

    update_data = registre_update_data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_registre, key, value)

    db_registre.updated_by = current_user["sub"]

    await db.commit()
    await db.refresh(db_registre)

    await FastAPICache.clear(namespace=f"registres_presence:{ecole_id}")
    await FastAPICache.clear(namespace=f"registre_presence:{ecole_id}:{registre_id}")
    return db_registre


@router.post(
    "/registres-presence/masse",
    response_model=schemas.RegistrePresence,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un registre de présence en masse",
)
async def marquer_presence_en_masse(
    registre_data: schemas.RegistrePresenceMasseCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_MANAGEMENT_ACCESS,
):
    """
    Crée un registre de présence en marquant tous les élèves d'un cours comme
    'Présent' par défaut, puis en appliquant les retards et les exceptions.
    """
    createur_id = current_user["sub"]

    # 1. Valider le cours et récupérer les élèves inscrits
    cours_res = await db.execute(
        select(Cours)
        .options(selectinload(Cours.classes).selectinload(Classe.eleves))
        .where(Cours.id == registre_data.cours_id, Cours.ecole_id == ecole_id)
    )
    cours = cours_res.scalars().first()
    if not cours or not cours.classes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cours avec ID {registre_data.cours_id} non trouvé ou sans classes associées.",
        )

    # Pour ce cas, nous prenons la première classe associée au cours.
    # Une logique plus complexe pourrait être nécessaire si un cours peut avoir plusieurs classes.
    classe_associee = cours.classes[0]
    eleves_inscrits = classe_associee.eleves

    # 2. Créer l'objet RegistrePresence
    db_registre = RegistrePresence(
        date_registre=registre_data.date_registre,
        cours_id=registre_data.cours_id,
        school_id=ecole_id,
        created_by=createur_id,
    )

    if not eleves_inscrits:
        db.add(db_registre)
        await db.commit()
        await db.refresh(db_registre)
        return db_registre

    # 3. Récupérer les IDs des élèves en retard pour ce jour
    retards_result = await db.execute(
        select(IncidentDisciplinaire.eleve_id).where(
            IncidentDisciplinaire.school_id == ecole_id,
            IncidentDisciplinaire.date_incident == registre_data.date_registre,
            IncidentDisciplinaire.type_infraction == TypeInfraction.RETARD,
        )
    )
    eleves_en_retard_ids = {row[0] for row in retards_result.all()}

    # 4. Préparer les exceptions de l'enseignant
    exceptions_enseignant = {
        exc.eleve_id: (exc.statut, exc.commentaire)
        for exc in registre_data.exceptions_presence
    }

    db.add(db_registre)
    await db.flush()  # Pour obtenir l'ID du registre

    # 5. Déterminer le statut de chaque élève et créer les présences
    presences_a_creer = []
    for eleve in eleves_inscrits:
        statut_final = TypeStatutPresence.PRESENT
        commentaire_final = None

        if eleve.id in exceptions_enseignant:
            statut_final, commentaire_final = exceptions_enseignant[eleve.id]
        elif eleve.id in eleves_en_retard_ids:
            statut_final = TypeStatutPresence.EN_RETARD

        presences_a_creer.append(
            Presence(
                registre_id=db_registre.id,
                eleve_id=eleve.id,
                statut=statut_final,
                commentaire=commentaire_final,
                school_id=ecole_id,
                created_by=createur_id,
            )
        )

    if presences_a_creer:
        db.add_all(presences_a_creer)

    try:
        await db.commit()
        await db.refresh(db_registre)
        # Recharger les présences pour la réponse
        # Invalider les caches pertinents
        await FastAPICache.clear(namespace=f"registres_presence:{ecole_id}")

        result = await db.execute(
            select(RegistrePresence)
            .options(selectinload(RegistrePresence.presences))
            .where(RegistrePresence.id == db_registre.id)
        )
        return result.scalars().first()
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Erreur de base de données: {e}",
        )


@router.delete(
    "/registres-presence/{registre_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer un registre de présence",
)
async def delete_registre_presence(
    registre_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """Supprime un registre de présence."""
    query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.school_id == ecole_id
    )
    result = await db.execute(query)
    db_registre = result.scalars().first()

    if not db_registre:
        raise HTTPException(status_code=404, detail="Registre de présence non trouvé.")

    await db.delete(db_registre)
    await db.commit()

    # Invalidation du cache pour la liste et l'entrée spécifique
    await FastAPICache.clear(namespace=f"registres_presence:{ecole_id}")
    await FastAPICache.clear(namespace=f"registre_presence:{ecole_id}:{registre_id}")

    return None


# ==============================================================================
# Endpoints pour Presence
# ==============================================================================


@router.post(
    "/registres-presence/{registre_id}/presences",
    response_model=schemas.Presence,
    status_code=status.HTTP_201_CREATED,
    summary="Ajouter une présence d'élève à un registre",
)
async def create_presence(
    registre_id: int,
    presence_data: schemas.PresenceCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_MANAGEMENT_ACCESS,
):
    """Crée un enregistrement de présence pour un élève dans un registre donné."""
    # Vérifier que le registre appartient à l'école
    registre_query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.school_id == ecole_id
    )
    registre_result = await db.execute(registre_query)
    if not registre_result.scalars().first():
        raise HTTPException(status_code=404, detail="Registre de présence non trouvé.")

    # Vérifier que l'élève appartient à l'école
    eleve_query = select(Eleve).where(
        Eleve.id == presence_data.eleve_id, Eleve.school_id == ecole_id
    )
    eleve_result = await db.execute(eleve_query)
    if not eleve_result.scalars().first():
        raise HTTPException(status_code=404, detail="Élève non trouvé.")

    db_presence = Presence(**presence_data.dict(), registre_id=registre_id)
    db.add(db_presence)
    try:
        await db.commit()
        await db.refresh(db_presence)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Une présence pour cet élève dans ce registre existe déjà.",
        )

    await FastAPICache.clear(namespace=f"presences:{ecole_id}:{registre_id}")
    return db_presence


@router.post(
    "/registres-presence/{registre_id}/presences/bulk",
    response_model=List[schemas.Presence],
    status_code=status.HTTP_201_CREATED,
    summary="Ajouter plusieurs présences à un registre",
)
async def create_presences_in_bulk(
    registre_id: int,
    presences_data: List[schemas.PresenceCreate],
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_MANAGEMENT_ACCESS,
):
    """Crée plusieurs enregistrements de présence pour un registre en une seule requête."""
    # Vérifier que le registre appartient à l'école
    registre_query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.school_id == ecole_id
    )
    registre_result = await db.execute(registre_query)
    if not registre_result.scalars().first():
        raise HTTPException(status_code=404, detail="Registre de présence non trouvé.")

    eleve_ids = {p.eleve_id for p in presences_data}
    # Vérification en masse des élèves
    valid_eleves_query = await db.execute(
        select(Eleve.id).where(Eleve.id.in_(eleve_ids), Eleve.school_id == ecole_id)
    )
    valid_eleve_ids = {e[0] for e in valid_eleves_query.all()}

    db_presences = []
    for presence_data in presences_data:
        if presence_data.eleve_id in valid_eleve_ids:
            db_presences.append(
                Presence(**presence_data.dict(), registre_id=registre_id)
            )

    if not db_presences:
        raise HTTPException(
            status_code=400,
            detail="Aucune présence valide à créer. Vérifiez les ID des élèves.",
        )

    db.add_all(db_presences)
    try:
        await db.commit()
        # Il n'est pas standard de rafraîchir en masse, on retourne les objets tels qu'ils sont
        # avant le commit, car ils contiennent déjà les bonnes données.
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflit de données. Une ou plusieurs présences existent déjà.",
        )

    await FastAPICache.clear(namespace=f"presences:{ecole_id}:{registre_id}")
    return db_presences


@router.get(
    "/presences",
    response_model=List[schemas.Presence],
    summary="Récupérer les fiches de présence",
)
async def get_presence_records(
    ecole_id: int = Path(..., description="ID de l'école"),
    registre_id: Optional[int] = None,
    classe_id: Optional[int] = None,
    eleve_id: Optional[int] = None,
    statut: Optional[str] = None,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """Récupère les fiches de présence avec des filtres optionnels."""
    query = (
        select(Presence)
        .join(RegistrePresence)
        .where(RegistrePresence.school_id == ecole_id)
    )

    if registre_id:
        query = query.where(Presence.registre_id == registre_id)
    if eleve_id:
        query = query.where(Presence.eleve_id == eleve_id)
    if statut:
        query = query.where(Presence.statut == statut)

    if classe_id:
        # Sous-requête pour trouver les élèves dans la classe spécifiée
        eleves_in_classe_subquery = (
            select(ClasseEleve.eleve_id)
            .where(ClasseEleve.classe_id == classe_id)
            .scalar_subquery()
        )
        query = query.where(Presence.eleve_id.in_(eleves_in_classe_subquery))

    result = await db.execute(query.order_by(Presence.id.desc()))
    return result.scalars().all()


@router.put(
    "/presences/{presence_id}",
    response_model=schemas.Presence,
    summary="Mettre à jour le statut d'une présence",
)
async def update_presence_status(
    presence_id: int,
    presence_update: schemas.PresenceUpdate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_JUSTIFICATION_ACCESS,
):
    """Met à jour le statut ou la justification d'une présence."""
    query = (
        select(Presence)
        .join(RegistrePresence)
        .where(Presence.id == presence_id, RegistrePresence.school_id == ecole_id)
    )
    result = await db.execute(query)
    db_presence = result.scalars().first()

    if not db_presence:
        raise HTTPException(status_code=404, detail="Fiche de présence non trouvée.")

    update_data = presence_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_presence, key, value)

    await db.commit()
    await db.refresh(db_presence)

    # Invalidation du cache
    await FastAPICache.clear(
        namespace=f"presences:{ecole_id}:{db_presence.registre_id}"
    )

    return db_presence


# ==============================================================================
# Endpoints pour IncidentDisciplinaire
# ==============================================================================


@router.post(
    "/incidents",
    response_model=schemas.IncidentDisciplinaire,
    status_code=status.HTTP_201_CREATED,
    summary="Signaler un nouvel incident disciplinaire",
)
async def create_incident(
    incident_data: schemas.IncidentDisciplinaireCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """Signale un nouvel incident disciplinaire."""
    rapporteur_id = current_user["sub"]

    # Vérifier que l'élève existe et appartient à la bonne école
    eleve_res = await db.execute(
        select(Eleve).where(
            Eleve.id == incident_data.eleve_id, Eleve.ecole_id == ecole_id
        )
    )
    if not eleve_res.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Élève avec ID {incident_data.eleve_id} non trouvé dans cette école.",
        )

    db_incident = IncidentDisciplinaire(
        **incident_data.dict(),
        created_by=rapporteur_id,
        school_id=ecole_id,
    )
    db.add(db_incident)
    try:
        await db.commit()
        await db.refresh(db_incident)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Erreur d'intégrité. Assurez-vous que toutes les références sont valides."
            ),
        )

    # Invalider le cache
    await FastAPICache.clear(namespace=f"incidents:{ecole_id}")
    return db_incident


@cache(namespace="incidents:{ecole_id}", expire=3600)
@router.get(
    "/incidents",
    response_model=List[schemas.IncidentDisciplinaire],
    summary="Lister les incidents disciplinaires",
)
async def get_incidents(
    ecole_id: int = Path(..., description="ID de l'école"),
    eleve_id: Optional[int] = None,
    classe_id: Optional[int] = None,
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """
    Récupère la liste des incidents disciplinaires pour une école.
    Les résultats sont mis en cache pendant une heure.
    """
    query = (
        select(IncidentDisciplinaire)
        .where(IncidentDisciplinaire.school_id == ecole_id)
        .options(selectinload(IncidentDisciplinaire.sanctions))
        .order_by(IncidentDisciplinaire.date_incident.desc())
    )

    if eleve_id:
        query = query.where(IncidentDisciplinaire.eleve_id == eleve_id)

    if classe_id:
        # Jointure via Eleve et ClasseEleve pour filtrer par classe
        query = (
            query.join(IncidentDisciplinaire.eleve)
            .join(Eleve.classes)
            .where(ClasseEleve.classe_id == classe_id, ClasseEleve.is_active == True)
        )

    result = await db.execute(query)
    return result.scalars().all()


@cache(namespace="incident:{ecole_id}:{incident_id}", expire=3600)
@router.get(
    "/incidents/{incident_id}",
    response_model=schemas.IncidentDisciplinaire,
    summary="Récupérer un incident par ID",
)
async def get_incident(
    incident_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """
    Récupère un incident disciplinaire spécifique par son ID.
    Le résultat est mis en cache pendant une heure.
    """
    query = (
        select(IncidentDisciplinaire)
        .where(
            IncidentDisciplinaire.id == incident_id,
            IncidentDisciplinaire.school_id == ecole_id,
        )
        .options(selectinload(IncidentDisciplinaire.sanctions))
    )
    result = await db.execute(query)
    incident = result.scalars().first()

    if not incident:
        raise HTTPException(status_code=404, detail="Incident non trouvé.")
    return incident


@router.put(
    "/incidents/{incident_id}",
    response_model=schemas.IncidentDisciplinaire,
    summary="Mettre à jour un incident",
)
async def update_incident(
    incident_id: int,
    incident_update_data: schemas.IncidentDisciplinaireUpdate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """
    Met à jour un incident existant.
    Invalide le cache pour la liste et l'incident spécifique.
    """
    modificateur_id = current_user["sub"]

    result = await db.execute(
        select(IncidentDisciplinaire).where(
            IncidentDisciplinaire.id == incident_id,
            IncidentDisciplinaire.school_id == ecole_id,
        )
    )
    db_incident = result.scalars().first()

    if not db_incident:
        raise HTTPException(status_code=404, detail="Incident non trouvé.")

    update_data = incident_update_data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_incident, key, value)
    db_incident.updated_by = modificateur_id

    try:
        await db.commit()
        await db.refresh(db_incident)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Erreur de mise à jour. Vérifiez les données fournies.",
        )

    await FastAPICache.clear(namespace=f"incidents:{ecole_id}")
    await FastAPICache.clear(namespace=f"incident:{ecole_id}:{incident_id}")
    return db_incident


@router.delete(
    "/incidents/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer un incident",
)
async def delete_incident(
    incident_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """
    Supprime un incident.
    Invalide le cache pour la liste et l'incident spécifique.
    """
    result = await db.execute(
        select(IncidentDisciplinaire).where(
            IncidentDisciplinaire.id == incident_id,
            IncidentDisciplinaire.school_id == ecole_id,
        )
    )
    db_incident = result.scalars().first()

    if not db_incident:
        raise HTTPException(status_code=404, detail="Incident non trouvé.")

    await db.delete(db_incident)
    await db.commit()

    await FastAPICache.clear(namespace=f"incidents:{ecole_id}")
    await FastAPICache.clear(namespace=f"incident:{ecole_id}:{incident_id}")
    return None


# ==============================================================================
# Endpoints pour SanctionDisciplinaire
# ==============================================================================


@router.post(
    "/incidents/{incident_id}/sanctions",
    response_model=schemas.SanctionDisciplinaire,
    status_code=status.HTTP_201_CREATED,
    summary="Créer une sanction pour un incident",
)
async def create_sanction_for_incident(
    incident_id: int,
    sanction_data: schemas.SanctionDisciplinaireCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """Crée une nouvelle sanction pour un incident disciplinaire donné."""
    createur_id = current_user["sub"]

    # Vérifier que l'incident parent existe et appartient à l'école
    incident_check = await db.execute(
        select(IncidentDisciplinaire.id).where(
            IncidentDisciplinaire.id == incident_id,
            IncidentDisciplinaire.school_id == ecole_id,
        )
    )
    if not incident_check.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident avec ID {incident_id} non trouvé dans cette école.",
        )

    db_sanction = SanctionDisciplinaire(
        **sanction_data.dict(),
        incident_id=incident_id,
        created_by=createur_id,
        school_id=ecole_id,
    )
    db.add(db_sanction)
    try:
        await db.commit()
        await db.refresh(db_sanction)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Erreur d'intégrité lors de la création de la sanction.",
        )

    # Invalidation du cache
    await FastAPICache.clear(
        namespace=f"sanctions_for_incident:{ecole_id}:{incident_id}"
    )
    await FastAPICache.clear(namespace=f"incident:{ecole_id}:{incident_id}")
    return db_sanction


@cache(namespace="sanctions_for_incident:{ecole_id}:{incident_id}", expire=3600)
@router.get(
    "/incidents/{incident_id}/sanctions",
    response_model=List[schemas.SanctionDisciplinaire],
    summary="Lister les sanctions pour un incident",
)
async def get_sanctions_for_incident(
    incident_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """Récupère toutes les sanctions associées à un incident spécifique."""
    # Vérifier que l'incident parent existe et appartient à l'école
    incident_check = await db.execute(
        select(IncidentDisciplinaire.id).where(
            IncidentDisciplinaire.id == incident_id,
            IncidentDisciplinaire.school_id == ecole_id,
        )
    )
    if not incident_check.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident avec ID {incident_id} non trouvé dans cette école.",
        )

    query = (
        select(SanctionDisciplinaire)
        .where(
            SanctionDisciplinaire.incident_id == incident_id,
            SanctionDisciplinaire.school_id == ecole_id,
        )
        .order_by(SanctionDisciplinaire.date_sanction.desc())
    )
    result = await db.execute(query)
    return result.scalars().all()


@cache(namespace="sanction:{ecole_id}:{sanction_id}", expire=3600)
@router.get(
    "/sanctions/{sanction_id}",
    response_model=schemas.SanctionDisciplinaire,
    summary="Récupérer une sanction par ID",
)
async def get_sanction(
    sanction_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """Récupère une sanction disciplinaire spécifique par son ID."""
    query = select(SanctionDisciplinaire).where(
        SanctionDisciplinaire.id == sanction_id,
        SanctionDisciplinaire.school_id == ecole_id,
    )
    result = await db.execute(query)
    sanction = result.scalars().first()

    if not sanction:
        raise HTTPException(status_code=404, detail="Sanction non trouvée.")
    return sanction


@router.put(
    "/sanctions/{sanction_id}",
    response_model=schemas.SanctionDisciplinaire,
    summary="Mettre à jour une sanction",
)
async def update_sanction(
    sanction_id: int,
    sanction_update_data: schemas.SanctionDisciplinaireUpdate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """Met à jour une sanction disciplinaire existante."""
    modificateur_id = current_user["sub"]

    result = await db.execute(
        select(SanctionDisciplinaire).where(
            SanctionDisciplinaire.id == sanction_id,
            SanctionDisciplinaire.school_id == ecole_id,
        )
    )
    db_sanction = result.scalars().first()

    if not db_sanction:
        raise HTTPException(status_code=404, detail="Sanction non trouvée.")

    update_data = sanction_update_data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_sanction, key, value)

    db_sanction.updated_by = modificateur_id
    await db.commit()
    await db.refresh(db_sanction)

    # Invalidation du cache
    await FastAPICache.clear(namespace=f"sanction:{ecole_id}:{sanction_id}")
    await FastAPICache.clear(
        namespace=f"sanctions_for_incident:{ecole_id}:{db_sanction.incident_id}"
    )

    return db_sanction


@router.delete(
    "/sanctions/{sanction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer une sanction",
)
async def delete_sanction(
    sanction_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = DISCIPLINE_MANAGEMENT_ACCESS,
):
    """Supprime une sanction disciplinaire."""
    result = await db.execute(
        select(SanctionDisciplinaire).where(
            SanctionDisciplinaire.id == sanction_id,
            SanctionDisciplinaire.school_id == ecole_id,
        )
    )
    db_sanction = result.scalars().first()

    if not db_sanction:
        raise HTTPException(status_code=404, detail="Sanction non trouvée.")

    incident_id = db_sanction.incident_id  # For cache invalidation

    await db.delete(db_sanction)
    await db.commit()

    # Invalidation du cache
    await FastAPICache.clear(namespace=f"sanction:{ecole_id}:{sanction_id}")
    await FastAPICache.clear(
        namespace=f"sanctions_for_incident:{ecole_id}:{incident_id}"
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ==============================================================================
# Endpoints pour Registres de Présence Quotidiens (Approche Simplifiée)
# ==============================================================================


@router.post(
    "/registres-quotidiens",
    response_model=schemas.RegistrePresence,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un registre de présence quotidien",
)
async def creer_registre_quotidien(
    registre_data: schemas.RegistrePresenceQuotidienCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = PRESENCE_MANAGEMENT_ACCESS,
):
    """
    Crée un registre de présence quotidien unique pour une classe.

    Ce registre est créé par l'enseignant de la première heure et contient
    la présence de tous les élèves de la classe pour la journée.
    """
    enseignant_id = current_user["sub"]

    # Vérifier qu'un registre n'existe pas déjà pour cette classe et cette date
    existing_query = select(RegistrePresence).where(
        RegistrePresence.classe_id == registre_data.classe_id,
        RegistrePresence.date == registre_data.date,
        RegistrePresence.tenant_id == str(ecole_id),
    )
    existing_result = await db.execute(existing_query)
    if existing_result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un registre de présence existe déjà pour cette classe et cette date.",
        )

    # Créer le registre
    db_registre = RegistrePresence(
        date=registre_data.date,
        classe_id=registre_data.classe_id,
        annee_scolaire_id=registre_data.annee_scolaire_id,
        enseignant_responsable_id=enseignant_id,
        est_complet=True,
        est_verrouille=False,
        commentaire_general=registre_data.commentaire_general,
        createur_id=enseignant_id,
        tenant_id=str(ecole_id),
    )

    db.add(db_registre)
    await db.flush()  # Pour obtenir l'ID du registre

    # Créer les enregistrements de présence
    for presence_data in registre_data.presences:
        db_presence = Presence(
            registre_id=db_registre.id,
            eleve_id=presence_data.eleve_id,
            statut=presence_data.statut,
            justification=presence_data.justification,
            commentaire=presence_data.commentaire,
            createur_id=enseignant_id,
            tenant_id=str(ecole_id),
        )
        db.add(db_presence)

    try:
        await db.commit()
        await db.refresh(db_registre)
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Erreur lors de la création du registre: {str(e)}",
        )

    # Invalidation du cache
    await FastAPICache.clear(namespace=f"registres_quotidiens:{ecole_id}")

    return db_registre


@cache(namespace="registres_quotidiens:{ecole_id}", expire=1800)  # 30 minutes
@router.get(
    "/registres-quotidiens",
    response_model=List[schemas.RegistrePresenceConsultation],
    summary="Lister les registres quotidiens",
)
async def lister_registres_quotidiens(
    ecole_id: int = Path(..., description="ID de l'école"),
    classe_id: Optional[int] = Query(None, description="Filtrer par classe"),
    date_debut: Optional[date] = Query(None, description="Date de début"),
    date_fin: Optional[date] = Query(None, description="Date de fin"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """Liste les registres de présence quotidiens avec filtres optionnels."""

    query = select(RegistrePresence).where(RegistrePresence.tenant_id == str(ecole_id))

    if classe_id:
        query = query.where(RegistrePresence.classe_id == classe_id)
    if date_debut:
        query = query.where(RegistrePresence.date >= date_debut)
    if date_fin:
        query = query.where(RegistrePresence.date <= date_fin)

    query = query.order_by(RegistrePresence.date.desc())

    result = await db.execute(query)
    registres = result.scalars().all()

    # Calculer les statistiques pour chaque registre
    registres_avec_stats = []
    for registre in registres:
        # Compter les présences par statut
        stats_query = select(Presence).where(Presence.registre_id == registre.id)
        stats_result = await db.execute(stats_query)
        presences = stats_result.scalars().all()

        total_eleves = len(presences)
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

        taux_presence = (presents / total_eleves * 100) if total_eleves > 0 else 0

        registre_consultation = schemas.RegistrePresenceConsultation(
            id=registre.id,
            date=registre.date,
            classe_id=registre.classe_id,
            enseignant_responsable_id=registre.enseignant_responsable_id,
            heure_appel=registre.heure_appel,
            est_complet=registre.est_complet,
            est_verrouille=registre.est_verrouille,
            commentaire_general=registre.commentaire_general,
            total_eleves=total_eleves,
            presents=presents,
            absents=absents,
            retards=retards,
            taux_presence=round(taux_presence, 2),
        )
        registres_avec_stats.append(registre_consultation)

    return registres_avec_stats


@cache(namespace="registre_quotidien:{ecole_id}:{registre_id}", expire=1800)
@router.get(
    "/registres-quotidiens/{registre_id}",
    response_model=schemas.RegistrePresence,
    summary="Consulter un registre quotidien",
)
async def consulter_registre_quotidien(
    registre_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = READ_ACCESS,
):
    """Consulte un registre de présence quotidien avec tous ses détails."""

    query = (
        select(RegistrePresence)
        .options(
            selectinload(RegistrePresence.presences),
            selectinload(RegistrePresence.signalements),
        )
        .where(
            RegistrePresence.id == registre_id,
            RegistrePresence.tenant_id == str(ecole_id),
        )
    )

    result = await db.execute(query)
    registre = result.scalars().first()

    if not registre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registre de présence non trouvé.",
        )

    return registre


# ==============================================================================
# Endpoints pour Signalements de Présence
# ==============================================================================


@router.post(
    "/registres-quotidiens/{registre_id}/signalements",
    response_model=schemas.SignalementPresence,
    status_code=status.HTTP_201_CREATED,
    summary="Signaler un changement de présence",
)
async def signaler_changement_presence(
    registre_id: int,
    signalement_data: schemas.SignalementPresenceCreate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["enseignant", "admin", "directeur_etudes", "directeur_discipline"]
        )
    ),
):
    """
    Permet à un enseignant de signaler un changement dans la présence d'un élève.

    Utilisé quand un enseignant observe qu'un élève marqué absent est en fait présent,
    ou vice versa, durant ses heures de cours.
    """
    enseignant_id = current_user["sub"]

    # Vérifier que le registre existe et appartient à cette école
    registre_query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.tenant_id == str(ecole_id)
    )
    registre_result = await db.execute(registre_query)
    registre = registre_result.scalars().first()

    if not registre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registre de présence non trouvé.",
        )

    if registre.est_verrouille:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce registre est verrouillé et ne peut plus être modifié.",
        )

    # Vérifier que l'élève existe dans ce registre
    presence_query = select(Presence).where(
        Presence.registre_id == registre_id,
        Presence.eleve_id == signalement_data.eleve_id,
    )
    presence_result = await db.execute(presence_query)
    presence = presence_result.scalars().first()

    if not presence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Élève non trouvé dans ce registre de présence.",
        )

    # Vérifier que le statut actuel correspond à celui indiqué
    if presence.statut != signalement_data.ancien_statut:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Le statut actuel de l'élève est {presence.statut}, pas {signalement_data.ancien_statut}.",
        )

    # Créer le signalement
    db_signalement = SignalementPresence(
        registre_id=registre_id,
        eleve_id=signalement_data.eleve_id,
        enseignant_signalant_id=enseignant_id,
        ancien_statut=signalement_data.ancien_statut,
        nouveau_statut=signalement_data.nouveau_statut,
        motif=signalement_data.motif,
        est_traite=False,
        tenant_id=str(ecole_id),
    )

    db.add(db_signalement)

    try:
        await db.commit()
        await db.refresh(db_signalement)
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Erreur lors de la création du signalement: {str(e)}",
        )

    # Invalidation du cache
    await FastAPICache.clear(namespace=f"signalements:{ecole_id}:{registre_id}")
    await FastAPICache.clear(namespace=f"registre_quotidien:{ecole_id}:{registre_id}")

    return db_signalement


@cache(namespace="signalements:{ecole_id}:{registre_id}", expire=900)  # 15 minutes
@router.get(
    "/registres-quotidiens/{registre_id}/signalements",
    response_model=List[schemas.SignalementPresence],
    summary="Lister les signalements d'un registre",
)
async def lister_signalements_registre(
    registre_id: int,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "directeur_discipline", "secretaire"]
        )
    ),
):
    """Liste tous les signalements pour un registre donné."""

    # Vérifier que le registre existe
    registre_query = select(RegistrePresence).where(
        RegistrePresence.id == registre_id, RegistrePresence.tenant_id == str(ecole_id)
    )
    registre_result = await db.execute(registre_query)
    if not registre_result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registre de présence non trouvé.",
        )

    query = (
        select(SignalementPresence)
        .where(
            SignalementPresence.registre_id == registre_id,
            SignalementPresence.tenant_id == str(ecole_id),
        )
        .order_by(SignalementPresence.heure_signalement.desc())
    )

    result = await db.execute(query)
    return result.scalars().all()


@router.put(
    "/signalements/{signalement_id}",
    response_model=schemas.SignalementPresence,
    summary="Traiter un signalement de présence",
)
async def traiter_signalement_presence(
    signalement_id: int,
    traitement_data: schemas.SignalementPresenceUpdate,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "directeur_discipline", "secretaire"]
        )
    ),
):
    """
    Traite un signalement de présence (accepter ou refuser le changement).

    Seuls les directeurs et secrétaires peuvent traiter les signalements.
    """
    traiteur_id = current_user["sub"]

    # Récupérer le signalement
    query = select(SignalementPresence).where(
        SignalementPresence.id == signalement_id,
        SignalementPresence.tenant_id == str(ecole_id),
    )
    result = await db.execute(query)
    signalement = result.scalars().first()

    if not signalement:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Signalement non trouvé."
        )

    if signalement.est_traite:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce signalement a déjà été traité.",
        )

    # Mettre à jour le signalement
    signalement.est_traite = traitement_data.est_traite
    signalement.decision = traitement_data.decision
    signalement.traite_par_id = traiteur_id
    signalement.date_traitement = datetime.utcnow()

    # Si le signalement est accepté, mettre à jour la présence
    if (
        traitement_data.est_traite
        and "accepté" in (traitement_data.decision or "").lower()
    ):
        presence_query = select(Presence).where(
            Presence.registre_id == signalement.registre_id,
            Presence.eleve_id == signalement.eleve_id,
        )
        presence_result = await db.execute(presence_query)
        presence = presence_result.scalars().first()

        if presence:
            presence.statut = signalement.nouveau_statut
            presence.commentaire = f"Modifié suite au signalement #{signalement_id}"

    try:
        await db.commit()
        await db.refresh(signalement)
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Erreur lors du traitement: {str(e)}",
        )

    # Invalidation du cache
    await FastAPICache.clear(
        namespace=f"signalements:{ecole_id}:{signalement.registre_id}"
    )
    await FastAPICache.clear(
        namespace=f"registre_quotidien:{ecole_id}:{signalement.registre_id}"
    )

    return signalement


# ==============================================================================
# Endpoints pour Rapports Consolidés - Directeur des Études
# ==============================================================================


@cache(
    namespace="rapport_presence_classe:{ecole_id}:{classe_id}:{date_debut}:{date_fin}",
    expire=1800,
)
@router.get(
    "/rapports/presence/classe/{classe_id}",
    response_model=RapportPresenceClasse,
    summary="Rapport consolidé de présence par classe",
    tags=["Rapports de Présence"],
    description="""
    Génère un rapport détaillé de présence pour une classe sur une période donnée.
    
    **Fonctionnalités :**
    - Statistiques par élève (présences, absences, retards, taux)
    - Vue d'ensemble de la classe (taux global, totaux)
    - Historique complet des registres sur la période
    - Données optimisées avec cache Redis (30 min)
    
    **Permissions requises :** Admin, Directeur des Études, Directeur de Discipline, Secrétaire
    
    **Cas d'usage :** Suivi individuel des élèves, bilans périodiques, réunions parents-enseignants
    """,
)
async def get_rapport_presence_classe(
    classe_id: int,
    date_debut: date = Query(..., description="Date de début de la période"),
    date_fin: date = Query(..., description="Date de fin de la période"),
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "directeur_discipline", "secretaire"]
        )
    ),
):
    """
    Génère un rapport consolidé de présence pour une classe sur une période donnée.

    Ce rapport permet au directeur des études de voir :
    - Tous les registres de présence de la classe sur la période
    - Statistiques globales de présence par élève
    - Taux de présence moyen de la classe
    - Détails par enseignant et par jour
    """

    # Vérifier que la classe existe et appartient à l'école
    classe_query = select(Classe).where(
        Classe.id == classe_id, Classe.ecole_id == ecole_id
    )
    classe_result = await db.execute(classe_query)
    classe = classe_result.scalars().first()

    if not classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Classe non trouvée."
        )

    # Récupérer tous les registres de présence pour la classe sur la période
    registres_query = (
        select(RegistrePresence)
        .where(
            RegistrePresence.classe_id == classe_id,
            RegistrePresence.date >= date_debut,
            RegistrePresence.date <= date_fin,
            RegistrePresence.tenant_id == str(ecole_id),
        )
        .order_by(RegistrePresence.date.desc())
    )

    registres_result = await db.execute(registres_query)
    registres = registres_result.scalars().all()

    # Récupérer toutes les présences pour ces registres
    if registres:
        registre_ids = [r.id for r in registres]
        presences_query = (
            select(Presence)
            .where(
                Presence.registre_id.in_(registre_ids),
                Presence.tenant_id == str(ecole_id),
            )
            .options(selectinload(Presence.eleve))
        )

        presences_result = await db.execute(presences_query)
        presences = presences_result.scalars().all()
    else:
        presences = []

    # Calculer les statistiques consolidées
    total_jours = len(registres)
    total_presences = len(presences)

    if total_presences > 0:
        presents = len([p for p in presences if p.statut in ["PRESENT", "RETARD"]])
        absents = len([p for p in presences if p.statut == "ABSENT"])
        excuses = len([p for p in presences if p.statut == "EXCUSE"])
        taux_presence_global = round((presents / total_presences) * 100, 1)
    else:
        presents = absents = excuses = 0
        taux_presence_global = 0.0

    # Statistiques par élève
    eleves_stats = {}
    for presence in presences:
        eleve_id = presence.eleve_id
        if eleve_id not in eleves_stats:
            eleves_stats[eleve_id] = {
                "eleve": presence.eleve,
                "total_jours": 0,
                "presents": 0,
                "absents": 0,
                "retards": 0,
                "excuses": 0,
                "taux_presence": 0.0,
            }

        eleves_stats[eleve_id]["total_jours"] += 1
        if presence.statut == "PRESENT":
            eleves_stats[eleve_id]["presents"] += 1
        elif presence.statut == "ABSENT":
            eleves_stats[eleve_id]["absents"] += 1
        elif presence.statut == "RETARD":
            eleves_stats[eleve_id]["retards"] += 1
        elif presence.statut == "EXCUSE":
            eleves_stats[eleve_id]["excuses"] += 1

    # Calculer le taux de présence par élève
    for stats in eleves_stats.values():
        if stats["total_jours"] > 0:
            stats["taux_presence"] = round(
                ((stats["presents"] + stats["retards"]) / stats["total_jours"]) * 100, 1
            )

    return {
        "classe": classe,
        "periode": {
            "date_debut": date_debut,
            "date_fin": date_fin,
            "total_jours": total_jours,
        },
        "statistiques_globales": {
            "total_presences_enregistrees": total_presences,
            "presents": presents,
            "absents": absents,
            "excuses": excuses,
            "taux_presence_global": taux_presence_global,
        },
        "statistiques_par_eleve": list(eleves_stats.values()),
        "registres": registres,
    }


@cache(
    namespace="rapport_presence_ecole:{ecole_id}:{date_debut}:{date_fin}", expire=1800
)
@router.get(
    "/rapports/presence/ecole",
    response_model=RapportPresenceEcole,
    summary="Rapport consolidé de présence pour toute l'école",
    tags=["Rapports de Présence"],
    description="""
    Génère un rapport global de présence pour toute l'école sur une période.
    
    **Fonctionnalités :**
    - Vue d'ensemble de toutes les classes
    - Comparaison des taux de présence entre classes
    - Statistiques globales de l'établissement
    - Identification des classes à problèmes
    
    **Permissions requises :** Admin, Directeur des Études, Directeur de Discipline
    
    **Cas d'usage :** Conseils de direction, bilans mensuels, pilotage établissement
    """,
)
async def get_rapport_presence_ecole(
    date_debut: date = Query(..., description="Date de début de la période"),
    date_fin: date = Query(..., description="Date de fin de la période"),
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "directeur_discipline"]
        )
    ),
):
    """
    Génère un rapport consolidé de présence pour toute l'école sur une période donnée.

    Permet au directeur des études de voir :
    - Statistiques globales de l'école
    - Taux de présence par classe
    - Comparaison entre les classes
    - Évolution sur la période
    """

    # Récupérer toutes les classes actives de l'école
    classes_query = (
        select(Classe)
        .where(Classe.ecole_id == ecole_id, Classe.est_archivee == False)
        .order_by(Classe.nom)
    )

    classes_result = await db.execute(classes_query)
    classes = classes_result.scalars().all()

    # Récupérer tous les registres de présence sur la période
    registres_query = (
        select(RegistrePresence)
        .where(
            RegistrePresence.date >= date_debut,
            RegistrePresence.date <= date_fin,
            RegistrePresence.tenant_id == str(ecole_id),
        )
        .options(selectinload(RegistrePresence.classe))
    )

    registres_result = await db.execute(registres_query)
    registres = registres_result.scalars().all()

    # Récupérer toutes les présences pour ces registres
    if registres:
        registre_ids = [r.id for r in registres]
        presences_query = select(Presence).where(
            Presence.registre_id.in_(registre_ids), Presence.tenant_id == str(ecole_id)
        )

        presences_result = await db.execute(presences_query)
        presences = presences_result.scalars().all()
    else:
        presences = []

    # Calculer les statistiques par classe
    stats_par_classe = {}
    for classe in classes:
        classe_registres = [r for r in registres if r.classe_id == classe.id]
        classe_presences = [
            p for p in presences if any(r.id == p.registre_id for r in classe_registres)
        ]

        if classe_presences:
            presents = len(
                [p for p in classe_presences if p.statut in ["PRESENT", "RETARD"]]
            )
            total = len(classe_presences)
            taux = round((presents / total) * 100, 1) if total > 0 else 0.0
        else:
            presents = total = 0
            taux = 0.0

        stats_par_classe[classe.id] = {
            "classe": classe,
            "total_registres": len(classe_registres),
            "total_presences": total,
            "presents": presents,
            "absents": len([p for p in classe_presences if p.statut == "ABSENT"]),
            "taux_presence": taux,
        }

    # Statistiques globales de l'école
    total_presences_ecole = len(presences)
    if total_presences_ecole > 0:
        presents_ecole = len(
            [p for p in presences if p.statut in ["PRESENT", "RETARD"]]
        )
        taux_presence_ecole = round((presents_ecole / total_presences_ecole) * 100, 1)
    else:
        presents_ecole = 0
        taux_presence_ecole = 0.0

    return {
        "ecole_id": ecole_id,
        "periode": {
            "date_debut": date_debut,
            "date_fin": date_fin,
            "total_jours_ouvres": len(set(r.date for r in registres)),
        },
        "statistiques_globales": {
            "total_classes": len(classes),
            "total_registres": len(registres),
            "total_presences_enregistrees": total_presences_ecole,
            "presents": presents_ecole,
            "absents": len([p for p in presences if p.statut == "ABSENT"]),
            "taux_presence_ecole": taux_presence_ecole,
        },
        "statistiques_par_classe": list(stats_par_classe.values()),
    }


# --- Justification des Absences ---
from fastapi import File, UploadFile
from app.utils.storage import save_upload_file


@router.post("/presences/{presence_id}/justifier", response_model=schemas.Presence)
async def justifier_presence(
    presence_id: int,
    justification: str,
    file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "directeur_discipline", "secretaire"]
        )
    ),
):
    """
    Justifie une absence ou un retard avec possibilité d'ajouter une pièce jointe.
    """
    query = select(Presence).where(Presence.id == presence_id)
    result = await db.execute(query)
    db_presence = result.scalar_one_or_none()

    if not db_presence:
        raise HTTPException(
            status_code=404, detail="Enregistrement de présence non trouvé"
        )

    db_presence.justification = justification
    db_presence.est_justifie = True
    db_presence.date_justification = datetime.now()
    # db_presence.justifie_par_id = current_user['sub']

    if file:
        file_url = await save_upload_file(file)
        db_presence.piece_jointe_url = file_url

    return db_presence


# ==============================================================================
# Routes Alias pour Compatibilité Frontend (/attendance/*)
# ==============================================================================


@router.get("/attendance/class/{classe_id}/date/{date}")
async def get_attendance_by_class_and_date_alias(
    classe_id: int,
    date: date,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "enseignant", "directeur_discipline"]
        )
    ),
):
    """
    Alias pour compatibilité frontend - Récupère les présences d'une classe pour une date.
    Redirige vers l'endpoint /registres-quotidiens existant.
    """
    query = (
        select(RegistrePresence)
        .where(
            RegistrePresence.classe_id == classe_id,
            RegistrePresence.date == date,
            RegistrePresence.tenant_id == str(ecole_id),
        )
        .options(selectinload(RegistrePresence.presences))
    )

    result = await db.execute(query)
    registre = result.scalars().first()

    if not registre:
        # Retourner liste vide si pas de registre pour cette date
        return []

    return registre.presences


@router.post("/attendance/mark")
async def mark_attendance_alias(
    attendance_data: dict,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "enseignant", "directeur_discipline"]
        )
    ),
):
    """
    Alias pour compatibilité frontend - Marque la présence d'un élève.

    Body attendu:
    {
        "eleve_id": int,
        "date": "YYYY-MM-DD",
        "statut": "present" | "absent" | "retard" | "excuse",
        "heure_arrivee": "HH:MM" (optionnel)
    }
    """
    from datetime import datetime

    eleve_id = attendance_data.get("eleve_id")
    date_str = attendance_data.get("date")
    statut = attendance_data.get("statut", "present")
    heure_arrivee_str = attendance_data.get("heure_arrivee")

    # Convertir la string date en objet date
    attendance_date = (
        datetime.strptime(date_str, "%Y-%m-%d").date()
        if isinstance(date_str, str)
        else date_str
    )

    # Trouver ou créer le registre pour cette date
    query = select(RegistrePresence).where(
        RegistrePresence.date == attendance_date,
        RegistrePresence.tenant_id == str(ecole_id),
    )
    result = await db.execute(query)
    registre = result.scalars().first()

    if not registre:
        # Créer un nouveau registre si nécessaire
        registre = RegistrePresence(
            date=attendance_date,
            tenant_id=str(ecole_id),
            createur_id=current_user["sub"],
        )
        db.add(registre)
        await db.flush()

    # Créer ou mettre à jour la présence
    presence_query = select(Presence).where(
        Presence.registre_id == registre.id, Presence.eleve_id == eleve_id
    )
    presence_result = await db.execute(presence_query)
    db_presence = presence_result.scalars().first()

    if db_presence:
        # Mettre à jour
        db_presence.statut = (
            TypeStatutPresence[statut.upper()] if isinstance(statut, str) else statut
        )
        if heure_arrivee_str:
            db_presence.heure_arrivee = datetime.strptime(
                heure_arrivee_str, "%H:%M"
            ).time()
    else:
        # Créer nouvelle présence
        db_presence = Presence(
            registre_id=registre.id,
            eleve_id=eleve_id,
            statut=(
                TypeStatutPresence[statut.upper()]
                if isinstance(statut, str)
                else statut
            ),
            tenant_id=str(ecole_id),
            createur_id=current_user["sub"],
        )
        if heure_arrivee_str:
            db_presence.heure_arrivee = datetime.strptime(
                heure_arrivee_str, "%H:%M"
            ).time()
        db.add(db_presence)

    await db.commit()
    await db.refresh(db_presence)
    return db_presence


@router.post("/attendance/justify")
async def justify_attendance_alias(
    presence_id: int,
    motif: str,
    fichier: Optional[UploadFile] = File(None),
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            [
                "admin",
                "directeur_etudes",
                "directeur_discipline",
                "secretaire",
                "parent",
            ]
        )
    ),
):
    """
    Alias pour compatibilité frontend - Justifie une absence.
    Redirige vers l'endpoint /presences/{id}/justifier existant.
    """
    return await justifier_presence(
        presence_id=presence_id,
        justification=motif,
        file=fichier,
        db=db,
        current_user=current_user,
    )


@router.get("/attendance/stats/student/{student_id}")
async def get_student_attendance_stats_alias(
    student_id: int,
    date_debut: Optional[date] = Query(None),
    date_fin: Optional[date] = Query(None),
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "enseignant", "parent"]
        )
    ),
):
    """
    Statistiques de présence pour un élève sur une période donnée.
    """
    from datetime import datetime, timedelta

    # Période par défaut : année scolaire en cours
    if not date_debut:
        date_debut = datetime.now().replace(month=9, day=1).date()
        if datetime.now().month < 9:
            date_debut = date_debut.replace(year=date_debut.year - 1)

    if not date_fin:
        date_fin = datetime.now().date()

    # Récupérer toutes les présences de l'élève sur la période
    query = (
        select(Presence)
        .where(Presence.eleve_id == student_id, Presence.tenant_id == str(ecole_id))
        .join(RegistrePresence)
        .where(RegistrePresence.date >= date_debut, RegistrePresence.date <= date_fin)
    )

    result = await db.execute(query)
    presences = result.scalars().all()

    # Calculer les statistiques
    total_jours = len(presences)
    presents = len(
        [
            p
            for p in presences
            if p.statut
            in [TypeStatutPresence.PRESENT, TypeStatutPresence.RETARD_JUSTIFIE]
        ]
    )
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
    justifies = len([p for p in presences if p.est_justifiee])

    taux_presence = (presents / total_jours * 100) if total_jours > 0 else 0.0

    return {
        "eleve_id": student_id,
        "periode": {"date_debut": date_debut, "date_fin": date_fin},
        "statistiques": {
            "total_jours": total_jours,
            "presents": presents,
            "absents": absents,
            "retards": retards,
            "justifies": justifies,
            "taux_presence": round(taux_presence, 2),
        },
    }


# ==============================================================================
# Endpoint pour Justification Groupée des Présences
# ==============================================================================


@router.put(
    "/presences/justifier",
    response_model=JustificationGroupeeResponse,
    summary="Justifier plusieurs présences en masse",
    tags=["Justifications"],
    description="""
    Justifie plusieurs absences ou retards en une seule opération.
    
    **Fonctionnalités :**
    - Traitement en masse de plusieurs présences
    - Validation automatique des statuts justifiables
    - Option de changement vers statut EXCUSE
    - Suivi détaillé des opérations réussies/échouées
    
    **Permissions requises :** Admin, Directeur des Études, Directeur de Discipline, Secrétaire
    
    **Cas d'usage :** Certificats médicaux groupés, événements scolaires, justifications administratives
    """,
)
async def justifier_presences_groupees(
    justification_data: JustificationGroupeeRequest,
    ecole_id: int = Path(..., description="ID de l'école"),
    db: AsyncSession = Depends(get_async_db),
    current_user: dict = Depends(
        security.require_role_in_school(
            ["admin", "directeur_etudes", "directeur_discipline", "secretaire"]
        )
    ),
):
    """
    Justifie plusieurs présences (absences/retards) en une seule opération.

    Permet aux responsables de :
    - Justifier plusieurs absences/retards simultanément
    - Appliquer la même justification à plusieurs élèves
    - Traiter efficacement les justifications en masse
    """

    # Vérifier que les IDs de présence existent et appartiennent à l'école
    presences_query = (
        select(Presence)
        .where(
            Presence.id.in_(justification_data.presence_ids),
            Presence.tenant_id == str(ecole_id),
        )
        .options(selectinload(Presence.eleve))
    )

    presences_result = await db.execute(presences_query)
    presences = presences_result.scalars().all()

    if len(presences) != len(justification_data.presence_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Une ou plusieurs présences non trouvées.",
        )

    # Vérifier que toutes les présences peuvent être justifiées (ABSENT ou RETARD)
    presences_non_justifiables = [
        p for p in presences if p.statut not in ["ABSENT", "RETARD"]
    ]

    if presences_non_justifiables:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Impossible de justifier des présences avec le statut PRESENT ou EXCUSE. "
            f"Présences concernées : {[p.id for p in presences_non_justifiables]}",
        )

    # Appliquer la justification à toutes les présences
    justifiees = []
    echecs = []

    try:
        for presence in presences:
            # Mettre à jour la présence
            presence.est_justifiee = True
            presence.motif_justification = justification_data.motif_justification
            presence.date_justification = datetime.now()
            presence.justifiee_par = current_user["sub"]

            # Optionnel : changer le statut vers EXCUSE si demandé
            if justification_data.changer_statut_excuse:
                presence.statut = StatutPresence.EXCUSE

            justifiees.append(
                {
                    "presence_id": presence.id,
                    "eleve_nom": f"{presence.eleve.prenom} {presence.eleve.nom}",
                    "ancien_statut": presence.statut.value,
                    "nouveau_statut": presence.statut.value,
                    "justifiee": True,
                }
            )

        await db.commit()

        # Invalider les caches liés aux présences
        for presence in presences:
            await FastAPICache.clear(namespace=f"presences:{ecole_id}")
            await FastAPICache.clear(
                namespace=f"registre_quotidien:{ecole_id}:{presence.registre_id}"
            )

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la justification : {str(e)}",
        )

    return {
        "total_demandees": len(justification_data.presence_ids),
        "total_justifiees": len(justifiees),
        "total_echecs": len(echecs),
        "justifications_appliquees": justifiees,
        "echecs": echecs,
        "motif_applique": justification_data.motif_justification,
        "justifiee_par": current_user["sub"],
        "date_justification": datetime.now(),
    }
