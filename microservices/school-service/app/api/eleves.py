"""
API pour la gestion des élèves
"""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    Path,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select
from datetime import datetime
from typing import List, Optional, Tuple

from ..db.database import get_async_db
from ..models.classe_eleve import ClasseEleve
from ..models.ecole import Classe
from ..models.eleve import Eleve, FraisScolaire, Paiement
from ..schemas.eleve import (
    Eleve as EleveSchema,
    EleveCreate,
    EleveDepart,
    EleveInscriptionCreate,
    EleveTransfert,
    EleveUpdate,
    FraisScolaire as FraisScolaireSchema,
    FraisScolaireCreate,
    Paiement as PaiementSchema,
    PaiementCreate,
    StatutEleve,
)
from ..utils.auth import check_role_in_ecole, verify_token

router = APIRouter()


async def _get_eleve_and_check_permissions(
    eleve_id: int, required_roles: List[str], db: AsyncSession, token: dict
) -> Tuple[Eleve, Classe]:
    """Helper to get an eleve and check for permissions."""
    stmt = select(Eleve).filter(
        Eleve.id == eleve_id, Eleve.est_archive.is_(False)
    )
    result = await db.execute(stmt)
    eleve = result.scalars().first()
    
    if not eleve:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Élève non trouvé"
        )

    # Trouver l'inscription active de l'élève (celle sans date de départ)
    stmt_inscription = select(ClasseEleve).filter(
        ClasseEleve.eleve_id == eleve_id, ClasseEleve.date_depart.is_(None)
    )
    result_inscription = await db.execute(stmt_inscription)
    inscription_active = result_inscription.scalars().first()

    if not inscription_active or not inscription_active.classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Impossible de trouver une classe active pour cet élève.",
        )

    classe = inscription_active.classe

    # Vérifier les permissions pour l'école de la classe
    await check_role_in_ecole(token, classe.ecole_id, required_roles)

    return eleve, classe


# Endpoints pour les élèves
@router.get("/", response_model=List[EleveSchema])
async def get_eleves(
    classe_id: Optional[int] = None,
    ecole_id: Optional[int] = None,
    search: Optional[str] = None,
    statut: Optional[str] = None,
    inclure_archives: bool = False,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Récupère la liste des élèves.
    Filtrable par classe, école, statut et archives.
    """
    # Construire la requête
    stmt = select(Eleve)
    if not inclure_archives:
        stmt = stmt.filter(Eleve.est_archive.is_(False))

    # Filtrer par classe
    if classe_id:
        stmt = stmt.join(ClasseEleve).filter(ClasseEleve.classe_id == classe_id)

    # Filtrer par école
    if ecole_id:
        stmt = stmt.join(Classe).filter(Classe.ecole_id == ecole_id)

        # Vérifier les permissions pour l'école spécifiée
        if "super_admin" not in token.get("roles", []):
            await check_role_in_ecole(
                token,
                ecole_id,
                [
                    "admin",
                    "prefet",
                    "directeur_etudes",
                    "directeur_discipline",
                    "secretaire",
                    "titulaire",
                    "enseignant",
                ],
            )

    # Filtrer par statut
    if statut:
        stmt = stmt.filter(Eleve.statut == statut)

    # Filtrer par recherche
    if search:
        stmt = stmt.filter(
            or_(
                Eleve.matricule.ilike(f"%{search}%"),
                Eleve.nom.ilike(f"%{search}%"),
                Eleve.postnom.ilike(f"%{search}%"),
                Eleve.prenom.ilike(f"%{search}%"),
            )
        )

    # Exécuter la requête avec pagination
    result = await db.execute(stmt.offset(skip).limit(limit))
    eleves = result.scalars().all()
    return eleves


@router.post("/", response_model=EleveSchema, status_code=status.HTTP_201_CREATED)
async def create_eleve(
    eleve: EleveCreate,
    classe_id: int,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Crée un nouvel élève et l'inscrit dans une classe.
    Nécessite des droits d'administrateur ou de secrétariat.
    """
    # 1. Récupérer la classe et vérifier les permissions
    stmt = select(Classe).filter(Classe.id == classe_id)
    result = await db.execute(stmt)
    classe = result.scalars().first()
    if not classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Classe non trouvée"
        )

    await check_role_in_ecole(
        token,
        classe.ecole_id,
        ["super_admin", "admin", "secretaire", "directeur_etudes"],
    )

    # 2. Vérifier si un élève avec le même matricule existe déjà dans l'école
    stmt_existing = (
        select(Eleve)
        .join(ClasseEleve, Eleve.id == ClasseEleve.eleve_id)
        .join(Classe, ClasseEleve.classe_id == Classe.id)
        .filter(Eleve.matricule == eleve.matricule, Classe.ecole_id == classe.ecole_id)
    )
    result_existing = await db.execute(stmt_existing)
    existing_eleve = result_existing.scalars().first()
    if existing_eleve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Un élève avec ce matricule existe déjà dans cette école",
        )

    # 3. Créer l'instance de l'élève
    # Extraire les données qui ne font pas partie du modèle Eleve
    inscription_data = {
        "date_inscription": eleve.date_inscription,
        "ecole_precedente": eleve.ecole_precedente,
    }
    eleve_data = eleve.dict(
        exclude={"date_inscription", "ecole_precedente"}, exclude_unset=True
    )

    db_eleve = Eleve(**eleve_data)
    db.add(db_eleve)
    await db.flush()  # Pour assigner un ID à db_eleve

    # 4. Créer l'inscription dans la table d'association
    if not classe.annee_scolaire_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="L'année scolaire pour cette classe n'est pas définie.",
        )

    inscription = ClasseEleve(
        eleve_id=db_eleve.id,
        classe_id=classe.id,
        annee_scolaire_id=classe.annee_scolaire_id,
        date_inscription=inscription_data["date_inscription"],
        ecole_precedente=inscription_data["ecole_precedente"],
    )
    db.add(inscription)

    # 5. Commit la transaction
    await db.commit()
    await db.refresh(db_eleve)

    return db_eleve


@router.post(
    "/{eleve_id}/inscriptions",
    response_model=EleveSchema,
    status_code=status.HTTP_201_CREATED,
)
async def inscrire_eleve_classe(
    eleve_id: int,
    inscription_data: EleveInscriptionCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Inscrit un élève existant dans une nouvelle classe.
    Vérifie d'abord si l'élève a déjà une inscription active.
    """
    required_roles = ["super_admin", "admin", "secretaire", "directeur_etudes"]

    # 1. Récupérer l'élève et vérifier les permissions
    db_eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    # 2. Vérifier si une inscription active existe déjà
    stmt_inscription = select(ClasseEleve).filter(
        ClasseEleve.eleve_id == eleve_id, ClasseEleve.date_depart.is_(None)
    )
    result_inscription = await db.execute(stmt_inscription)
    inscription_active = result_inscription.scalars().first()

    if inscription_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"L'élève est déjà inscrit dans la classe {inscription_active.classe.nom} depuis le {inscription_active.date_inscription}.",
        )

    # 3. Vérifier que la nouvelle classe existe et appartient à la bonne école
    stmt_classe = select(Classe).filter(Classe.id == inscription_data.classe_id)
    result_classe = await db.execute(stmt_classe)
    classe = result_classe.scalars().first()
    if not classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La classe spécifiée n'existe pas.",
        )

    # Assurer que la classe est dans la même école que celle pour laquelle l'utilisateur a des droits
    await check_role_in_ecole(token, classe.ecole_id, required_roles)

    # 4. Créer la nouvelle inscription
    nouvelle_inscription = ClasseEleve(
        eleve_id=eleve_id,
        classe_id=inscription_data.classe_id,
        date_inscription=inscription_data.date_inscription,
    )

    try:
        db.add(nouvelle_inscription)
        db_eleve.statut = StatutEleve.INSCRIT  # S'assurer que le statut est correct
        await db.commit()
        await db.refresh(db_eleve)
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Une erreur est survenue lors de l'inscription : {e}",
        )

    return db_eleve


@router.get("/{eleve_id}", response_model=EleveSchema)
async def get_eleve(
    eleve_id: int = Path(..., gt=0),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """Récupère les détails d'un élève spécifique."""
    required_roles = [
        "super_admin",
        "admin",
        "prefet",
        "directeur_etudes",
        "directeur_discipline",
        "secretaire",
        "titulaire",
        "enseignant",
        "parent",
    ]
    eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )
    return eleve


@router.put("/{eleve_id}", response_model=EleveSchema)
async def update_eleve(
    eleve_id: int,
    eleve_data: EleveUpdate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """Met à jour les informations d'un élève."""
    required_roles = ["super_admin", "admin", "secretaire", "directeur_etudes"]
    eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    update_data = eleve_data.dict(exclude_unset=True)

    # La classe ne doit pas être mise à jour via cet endpoint.
    if "classe_id" in update_data:
        del update_data["classe_id"]

    for key, value in update_data.items():
        setattr(eleve, key, value)

    db.commit()
    db.refresh(eleve)
    return eleve


@router.delete("/{eleve_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_eleve(
    eleve_id: int, db: AsyncSession = Depends(get_async_db), token: dict = Depends(verify_token)
):
    """Archive un élève (suppression logique)."""
    required_roles = ["super_admin", "admin", "secretaire"]
    db_eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    if db_eleve.est_archive:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cet élève est déjà archivé.",
        )

    db_eleve.est_archive = True
    db_eleve.archive_le = datetime.utcnow()
    db.commit()


@router.post("/{eleve_id}/transferer", response_model=EleveSchema)
async def transferer_eleve(
    eleve_id: int,
    transfert: EleveTransfert,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Transfère un élève d'une classe à une autre.
    - Clôture l'ancienne inscription en ajoutant une date de départ.
    - Crée une nouvelle inscription dans la nouvelle classe.
    Nécessite des droits d'administrateur, de secrétariat ou de direction des études.
    """
    required_roles = ["super_admin", "admin", "secretaire", "directeur_etudes"]

    # 1. Récupérer l'élève et son inscription active
    db_eleve, ancienne_classe = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    # 2. Récupérer la nouvelle classe
    stmt_nouvelle_classe = select(Classe).filter(Classe.id == transfert.nouvelle_classe_id)
    result_nouvelle_classe = await db.execute(stmt_nouvelle_classe)
    nouvelle_classe = result_nouvelle_classe.scalars().first()
    if not nouvelle_classe:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Nouvelle classe non trouvée"
        )

    # 3. Vérifier que les deux classes sont dans la même école
    if ancienne_classe.ecole_id != nouvelle_classe.ecole_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le transfert d'élèves n'est autorisé qu'au sein de la même école.",
        )

    # 4. Vérifier que l'élève n'est pas déjà dans la nouvelle classe
    if ancienne_classe.id == nouvelle_classe.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="L'élève est déjà dans cette classe.",
        )

    # 5. Récupérer l'inscription active pour la mettre à jour
    stmt_inscription_active = select(ClasseEleve).filter(
        ClasseEleve.eleve_id == eleve_id, ClasseEleve.date_depart.is_(None)
    )
    result_inscription_active = await db.execute(stmt_inscription_active)
    inscription_active = result_inscription_active.scalars().first()

    if not inscription_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucune inscription active trouvée pour cet élève. Impossible de transférer.",
        )

    # 6. Procéder au transfert dans une transaction
    try:
        # Clôturer l'ancienne inscription
        inscription_active.date_depart = transfert.date_transfert

        # Créer la nouvelle inscription
        nouvelle_inscription = ClasseEleve(
            eleve_id=db_eleve.id,
            classe_id=nouvelle_classe.id,
            annee_scolaire_id=nouvelle_classe.annee_scolaire_id,
            date_inscription=transfert.date_transfert,
        )
        db.add(nouvelle_inscription)

        db.commit()
        db.refresh(db_eleve)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Une erreur est survenue lors du transfert : {e}",
        )

    return db_eleve


@router.post("/{eleve_id}/depart", response_model=EleveSchema)
async def depart_eleve(
    eleve_id: int,
    depart_data: EleveDepart,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """
    Gère le départ d'un élève (transfert, abandon, exclusion, diplôme).
    - Clôture l'inscription active en ajoutant une date de départ.
    - Met à jour le statut général de l'élève.
    Nécessite des droits de secrétariat ou de direction des études.
    """
    required_roles = ["super_admin", "admin", "secretaire", "directeur_etudes"]

    # 1. Récupérer l'élève et son inscription active
    db_eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    # 2. Récupérer l'inscription active pour la mettre à jour
    stmt_inscription_active = select(ClasseEleve).filter(
        ClasseEleve.eleve_id == eleve_id, ClasseEleve.date_depart.is_(None)
    )
    result_inscription_active = await db.execute(stmt_inscription_active)
    inscription_active = result_inscription_active.scalars().first()

    if not inscription_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucune inscription active trouvée pour cet élève. Impossible de le faire partir.",
        )

    # 3. Procéder à la mise à jour dans une transaction
    try:
        # Clôturer l'inscription
        inscription_active.date_depart = depart_data.date_depart

        # Mettre à jour le statut de l'élève
        db_eleve.statut = depart_data.nouveau_statut

        db.commit()
        db.refresh(db_eleve)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Une erreur est survenue lors de la mise à jour : {e}",
        )

    return db_eleve


# Endpoints pour les frais scolaires
@router.get("/{eleve_id}/frais", response_model=List[FraisScolaireSchema])
async def get_frais_scolaires(
    eleve_id: int, db: AsyncSession = Depends(get_async_db), token: dict = Depends(verify_token)
):
    """Récupère les frais scolaires d'un élève."""
    required_roles = [
        "super_admin",
        "admin",
        "secretaire",
        "comptable",
        "directeur_etudes",
    ]
    eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    return eleve.frais_scolaires


@router.post(
    "/{eleve_id}/frais",
    response_model=FraisScolaireSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_frais_scolaire(
    eleve_id: int,
    frais: FraisScolaireCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """Crée des frais scolaires pour un élève."""
    required_roles = ["super_admin", "admin", "comptable"]
    eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    db_frais = FraisScolaire(**frais.dict(), eleve_id=eleve.id)

    db.add(db_frais)
    db.commit()
    db.refresh(db_frais)

    return db_frais


@router.post(
    "/{eleve_id}/frais/{frais_id}/paiements",
    response_model=PaiementSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_paiement(
    eleve_id: int,
    frais_id: int,
    paiement: PaiementCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token),
):
    """Enregistre un paiement pour des frais scolaires."""
    required_roles = ["super_admin", "admin", "comptable"]
    eleve, _ = await _get_eleve_and_check_permissions(
        eleve_id, required_roles, db, token
    )

    stmt_frais = select(FraisScolaire).filter(FraisScolaire.id == frais_id, FraisScolaire.eleve_id == eleve_id)
    result_frais = await db.execute(stmt_frais)
    frais = result_frais.scalars().first()
    if not frais:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Frais scolaires non trouvés"
        )

    db_paiement = Paiement(**paiement.dict(), frais_scolaire_id=frais.id)
    db.add(db_paiement)

    # Mettre à jour le montant payé et le statut des frais scolaires
    frais.montant_paye += paiement.montant
    if frais.montant_paye >= frais.montant_total:
        frais.est_solde = True

    db.commit()
    db.refresh(db_paiement)

    return db_paiement
