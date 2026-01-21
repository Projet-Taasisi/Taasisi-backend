"""
API pour la gestion des écoles, des années scolaires, des sections et des classes.
"""

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Path,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from typing import List, Optional
from datetime import datetime

from ..db.database import get_async_db
from ..models.ecole import AnneeScolaire, Classe, Ecole, SectionEcole
from ..models.classe_eleve import ClasseEleve
from ..schemas.ecole import (
    AnneeScolaire as AnneeScolaireSchema,
    AnneeScolaireCreate,
    Classe as ClasseSchema,
    ClasseBulkCreate,
    ClasseBulkCreateResponse,
    Ecole as EcoleSchema,
    EcoleCreate,
    EcoleUpdate,
    EcolePaginated,
    EleveClasseTransfertBulk,
    EleveClasseTransfertResponse,
)
from ..dependencies.security import (
    get_current_user_with_school_check,
    GLOBAL_SUPER_ADMIN_ACCESS,
    ADMIN_ECOLE_ACCESS,
    DIRECTEUR_ETUDES_ECOLE_ACCESS,
    SECRETAIRE_ECOLE_ACCESS,
)
from fastapi_cache import FastAPICache
from fastapi_cache.decorator import cache


router = APIRouter()


# Endpoints pour les écoles
@router.get("/", response_model=EcolePaginated)
@cache(namespace="ecoles_list", expire=3600)
async def get_ecoles(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    ville: Optional[str] = None,
    active_only: Optional[bool] = None,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(GLOBAL_SUPER_ADMIN_ACCESS),
):
    """
    Récupère la liste de toutes les écoles avec pagination. Accès réservé aux super administrateurs.
    """
    try:
        # Construction de la requête de base
        stmt = select(Ecole).filter(Ecole.est_supprime == False)
        
        # Filtre de recherche (nom, code ou ville)
        if search:
            search_filter = or_(
                Ecole.nom.ilike(f"%{search}%"),
                Ecole.code.ilike(f"%{search}%"),
                Ecole.ville.ilike(f"%{search}%")
            )
            stmt = stmt.filter(search_filter)
            
        # Filtre par ville spécifique (si fourni séparément)
        if ville:
            stmt = stmt.filter(Ecole.ville == ville)
            
        # Filtre de statut (Optionnel)
        if active_only is not None:
            stmt = stmt.filter(Ecole.est_active == active_only)

        # Compter le total sans pagination
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await db.execute(count_stmt)
        total = total_result.scalar_one()

        # Récupérer les données avec pagination
        result = await db.execute(stmt.offset(skip).limit(limit))
        ecoles = result.scalars().all()
        
        return {
            "items": ecoles,
            "total": total,
            "page": (skip // limit) + 1 if limit > 0 else 1,
            "size": limit
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise e


@router.post("/", response_model=EcoleSchema, status_code=status.HTTP_201_CREATED)
async def create_ecole(
    ecole: EcoleCreate,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(GLOBAL_SUPER_ADMIN_ACCESS),
):
    """
    Crée une nouvelle école. Accès réservé aux super administrateurs.
    """
    stmt = select(Ecole).filter(Ecole.code == ecole.code)
    result = await db.execute(stmt)
    existing_ecole = result.scalars().first()
    if existing_ecole:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une école avec ce code existe déjà",
        )
    db_ecole = Ecole(**ecole.dict(), est_active=True)
    db.add(db_ecole)
    await db.commit()
    await db.refresh(db_ecole)
    await FastAPICache.clear(namespace="ecoles_list")
    return db_ecole


@router.get("/{ecole_id}", response_model=EcoleSchema)
@cache(namespace="ecole:{ecole_id}", expire=3600)
async def get_ecole(
    ecole_id: int = Path(..., gt=0),
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(get_current_user_with_school_check),
):
    """
    Récupère les détails d'une école spécifique. Tout utilisateur de l'école peut accéder.
    """
    stmt = select(Ecole).filter(Ecole.id == ecole_id, Ecole.est_supprime == False)
    result = await db.execute(stmt)
    ecole = result.scalars().first()
    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="École non trouvée"
        )
    return ecole


@router.put("/{ecole_id}", response_model=EcoleSchema)
async def update_ecole(
    ecole_id: int,
    ecole_data: EcoleUpdate,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(ADMIN_ECOLE_ACCESS),
):
    """
    Met à jour les détails d'une école. Accès réservé aux administrateurs de l'école.
    """
    stmt = select(Ecole).filter(Ecole.id == ecole_id, Ecole.est_supprime == False)
    result = await db.execute(stmt)
    ecole = result.scalars().first()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="École non trouvée"
        )

    update_data = ecole_data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(ecole, key, value)

    await db.commit()
    await db.refresh(ecole)

    # Invalider le cache pour la liste et l'entrée spécifique
    await FastAPICache.clear(namespace="ecoles_list")
    await FastAPICache.clear(namespace=f"ecole:{ecole_id}")
    return ecole


@router.delete("/{ecole_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ecole(
    ecole_id: int,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(GLOBAL_SUPER_ADMIN_ACCESS),
):
    """
    Supprime une école (suppression logique). Accès réservé aux super administrateurs.
    """
    stmt = select(Ecole).filter(Ecole.id == ecole_id, not Ecole.est_supprime)
    result = await db.execute(stmt)
    ecole = result.scalars().first()

    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="École non trouvée"
        )

    ecole.est_supprime = True
    ecole.est_active = False
    ecole.date_suppression = datetime.utcnow()

    await db.commit()

    # Invalider le cache pour la liste et l'entrée spécifique
    await FastAPICache.clear(namespace="ecoles_list")
    await FastAPICache.clear(namespace=f"ecole:{ecole_id}")
    return None


# Endpoints pour les années scolaires
@router.get("/{ecole_id}/annees-scolaires", response_model=List[AnneeScolaireSchema])
@cache(namespace="annees_scolaires:{ecole_id}", expire=3600)
async def get_annees_scolaires(
    ecole_id: int,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(get_current_user_with_school_check),
):
    """
    Récupère la liste des années scolaires pour une école.
    """
    stmt = select(AnneeScolaire).filter(
        AnneeScolaire.ecole_id == ecole_id, AnneeScolaire.est_supprime == False
    )
    result = await db.execute(stmt)
    annees = result.scalars().all()
    return annees


@router.post(
    "/{ecole_id}/annees-scolaires",
    response_model=AnneeScolaireSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_annee_scolaire(
    ecole_id: int,
    annee_scolaire: AnneeScolaireCreate,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(ADMIN_ECOLE_ACCESS),
):
    """
    Crée une nouvelle année scolaire pour une école. Accès admin de l'école.
    """
    stmt = select(Ecole).filter(Ecole.id == ecole_id, not Ecole.est_supprime)
    result = await db.execute(stmt)
    ecole = result.scalars().first()
    if not ecole:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="École non trouvée"
        )

    stmt = select(AnneeScolaire).filter(
        AnneeScolaire.ecole_id == ecole_id,
        AnneeScolaire.libelle == annee_scolaire.libelle,
        AnneeScolaire.est_supprime == False,
    )
    result = await db.execute(stmt)
    existing_annee = result.scalars().first()

    if existing_annee:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une année scolaire avec ce libellé existe déjà pour cette école",
        )

    db_annee = AnneeScolaire(**annee_scolaire.dict(), ecole_id=ecole_id)
    await db.add(db_annee)
    await db.commit()
    await db.refresh(db_annee)
    await FastAPICache.clear(namespace=f"annees_scolaires:{ecole_id}")
    return db_annee


@router.post(
    "/{ecole_id}/classes/bulk",
    response_model=ClasseBulkCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_classes_bulk(
    ecole_id: int,
    classe_data: ClasseBulkCreate,
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(DIRECTEUR_ETUDES_ECOLE_ACCESS),
):
    """
    Cree plusieurs classes en masse pour une ecole. Accès Directeur des Etudes.

    Args:
        ecole_id: ID de l'ecole.
        classe_data: Donnees des classes a creer.
        db: Session de base de donnees asynchrone.
        payload: Donnees de l'utilisateur authentifie.

    Returns:
        Un objet contenant les listes des classes creees et ignorees.

    Raises:
        HTTPException: Si l'ecole ou une section n'existe pas, ou si une classe existe deja.
    """
    created_classes_list = []
    skipped_classes_list = []

    # Verifier que l'annee scolaire existe
    stmt_annee = select(AnneeScolaire).filter(
        AnneeScolaire.id == classe_data.annee_scolaire_id,
        AnneeScolaire.ecole_id == ecole_id,
    )
    result_annee = await db.execute(stmt_annee)
    if not result_annee.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Annee scolaire avec ID {classe_data.annee_scolaire_id} non trouvee",
        )

    for classe_create in classe_data.classes:
        # Verifier si la classe existe deja pour cette annee
        stmt_existing = select(Classe).filter_by(
            nom=classe_create.nom,
            ecole_id=ecole_id,
            annee_scolaire_id=classe_data.annee_scolaire_id,
        )
        result_existing = await db.execute(stmt_existing)
        if result_existing.scalars().first():
            skipped_classes_list.append(classe_create.nom)
            continue

        # Verifier la section si elle est fournie
        if classe_create.section_id:
            stmt_section = select(SectionEcole).filter_by(
                id=classe_create.section_id, ecole_id=ecole_id
            )
            result_section = await db.execute(stmt_section)
            if not result_section.scalars().first():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Section avec ID {classe_create.section_id} non trouvee",
                )

        new_classe = Classe(
            **classe_create.dict(),
            ecole_id=ecole_id,
            annee_scolaire_id=classe_data.annee_scolaire_id,
        )
        db.add(new_classe)
        created_classes_list.append(new_classe)

    if created_classes_list:
        await db.commit()
        for cls in created_classes_list:
            await db.refresh(cls)

    # Invalidation du cache
    await FastAPICache.clear(namespace=f"classes:{ecole_id}")

    return ClasseBulkCreateResponse(
        message=f"{len(created_classes_list)} classes creees, {len(skipped_classes_list)} ignorees.",
        classes_creees=[ClasseSchema.from_orm(c) for c in created_classes_list],
        classes_ignorees=skipped_classes_list,
    )


@router.post(
    "/{ecole_id}/classes/{classe_id}/eleves/transfert/bulk",
    response_model=EleveClasseTransfertResponse,
)
async def transferer_eleves_en_masse(
    ecole_id: int = Path(..., description="ID de l'école"),
    classe_id: int = Path(..., description="ID de la classe d'origine"),
    transfert_data: EleveClasseTransfertBulk = Body(
        ..., description="Données de transfert des élèves"
    ),
    db: AsyncSession = Depends(get_async_db),
    payload: dict = Depends(SECRETAIRE_ECOLE_ACCESS),
):
    """
    Transfere plusieurs eleves d'une classe a une autre en une seule operation.

    Cette operation necessite des permissions de Secretaire, Directeur des Etudes, ou Admin Ecole.
    """
    # Vérifier que la classe d'origine existe et appartient à l'école
    stmt_origine = select(Classe).filter(
        Classe.id == classe_id, Classe.ecole_id == ecole_id
    )
    result_origine = await db.execute(stmt_origine)
    classe_origine = result_origine.scalars().first()
    if not classe_origine:
        raise HTTPException(status_code=404, detail="Classe d'origine non trouvee")

    # Vérifier que la classe de destination existe
    stmt_dest = select(Classe).filter(
        Classe.id == transfert_data.classe_destination_id, Classe.ecole_id == ecole_id
    )
    result_dest = await db.execute(stmt_dest)
    classe_destination = result_dest.scalars().first()
    if not classe_destination:
        raise HTTPException(status_code=404, detail="Classe de destination non trouvee")

    # Compter les élèves dans la classe de destination
    count_stmt = select(func.count(ClasseEleve.eleve_id)).filter(
        ClasseEleve.classe_id == transfert_data.classe_destination_id
    )
    eleves_count = (await db.execute(count_stmt)).scalar_one()
    places_disponibles = classe_destination.capacite - eleves_count

    if places_disponibles <= 0:
        raise HTTPException(status_code=400, detail="Classe de destination pleine")

    # Trouver les élèves à transférer
    links_stmt = select(ClasseEleve).filter(
        ClasseEleve.classe_id == classe_id,
        ClasseEleve.eleve_id.in_(transfert_data.eleve_ids),
    )
    links_result = await db.execute(links_stmt)
    links_a_supprimer = links_result.scalars().all()
    eleves_a_transferer_ids = [link.eleve_id for link in links_a_supprimer]

    # Créer les nouveaux liens
    liens_a_creer = [
        ClasseEleve(classe_id=transfert_data.classe_destination_id, eleve_id=eleve_id)
        for eleve_id in eleves_a_transferer_ids[:places_disponibles]
    ]

    # Opérations de base de données
    for link in links_a_supprimer:
        await db.delete(link)

    db.add_all(liens_a_creer)
    await db.commit()

    eleves_transferes = len(liens_a_creer)
    eleves_ignores = len(transfert_data.eleve_ids) - eleves_transferes

    return EleveClasseTransfertResponse(
        success=True,
        message=f"{eleves_transferes} eleve(s) transferes, {eleves_ignores} ignores.",
        eleves_transferes=eleves_transferes,
        eleves_ignores=eleves_ignores,
        classe_origine=classe_origine.nom,
        classe_destination=classe_destination.nom,
    )
