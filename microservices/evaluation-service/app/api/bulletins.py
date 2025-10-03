"""
API endpoints pour la gestion des bulletins et des résultats par cours
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from typing import List, Optional
import logging

from ..db.database import get_async_db
from ..models.evaluation import Bulletin, ResultatCours, Periode
from ..schemas.evaluation import (
    Bulletin as BulletinSchema,
    BulletinCreate,
    BulletinUpdate,
    BulletinDetail,
    ResultatCours as ResultatCoursSchema,
    ResultatCoursCreate
)
from ..utils.auth import (
    verify_token,
    titulaire_or_higher,
    directeur_etudes_or_higher
)
from ..utils.cache import tenant_aware_cache, invalidate_cache_for_tenant
from ..utils.communication_service import publish_message
from ..utils.paiement import verifier_eleve_en_regle

# Configuration du logger
logger = logging.getLogger("evaluation-service.bulletins")

# Création du routeur
router = APIRouter()

@router.post("/", response_model=BulletinSchema, status_code=status.HTTP_201_CREATED)
async def create_bulletin(
    bulletin: BulletinCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """
    Crée un nouveau bulletin
    Nécessite le rôle de titulaire ou supérieur
    """
    try:
        # Vérifier si un bulletin existe déjà pour cet élève et cette période
        existing_query = select(Bulletin).where(
            Bulletin.eleve_id == bulletin.eleve_id,
            Bulletin.periode_id == bulletin.periode_id
        )
        existing_result = await db.execute(existing_query)
        existing_bulletin = existing_result.scalar_one_or_none()
        
        if existing_bulletin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Un bulletin existe déjà pour cet élève dans cette période"
            )
        
        # Création du nouveau bulletin
        db_bulletin = Bulletin(**bulletin.dict())
        db.add(db_bulletin)
        await db.commit()
        await db.refresh(db_bulletin)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(bulletin.tenant_id, "bulletins*")
        
        return db_bulletin
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Une erreur d'intégrité s'est produite"
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la création d'un bulletin: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création du bulletin"
        )

@router.get("/", response_model=List[BulletinSchema])
@tenant_aware_cache(expire=300)
async def get_bulletins(
    eleve_id: Optional[int] = Query(None, description="Filtrer par élève"),
    classe_id: Optional[int] = Query(None, description="Filtrer par classe"),
    periode_id: Optional[int] = Query(None, description="Filtrer par période"),
    est_publie: Optional[bool] = Query(None, description="Filtrer par statut de publication"),
    est_frais_scolaire_paye: Optional[bool] = Query(None, description="Filtrer par statut de paiement des frais"),
    skip: int = Query(0, ge=0, description="Nombre d'éléments à sauter"),
    limit: int = Query(100, ge=1, le=100, description="Nombre maximum d'éléments à retourner"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère la liste des bulletins
    Possibilité de filtrer par élève, classe, période et statut
    """
    from sqlalchemy import select
    
    query = select(Bulletin)
    
    # Application des filtres
    if eleve_id is not None:
        query = query.filter(Bulletin.eleve_id == eleve_id)
    
    if classe_id is not None:
        query = query.filter(Bulletin.classe_id == classe_id)
    
    if periode_id is not None:
        query = query.filter(Bulletin.periode_id == periode_id)
    
    if est_publie is not None:
        query = query.filter(Bulletin.est_publie == est_publie)
    
    if est_frais_scolaire_paye is not None:
        query = query.filter(Bulletin.est_frais_scolaire_paye == est_frais_scolaire_paye)
    
    # Tri par période et élève
    query = query.order_by(Bulletin.periode_id.desc(), Bulletin.eleve_id)
    
    # Pagination
    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    bulletins = result.scalars().all()
    
    return bulletins

@router.get("/{bulletin_id}", response_model=BulletinDetail)
@tenant_aware_cache(expire=300)
async def get_bulletin(
    bulletin_id: int = Path(..., description="ID du bulletin"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère un bulletin par son ID avec des détails supplémentaires
    """
    # Récupérer le bulletin de base
    query = select(Bulletin).filter(Bulletin.id == bulletin_id)
    result = await db.execute(query)
    bulletin = result.scalar_one_or_none()
    
    if bulletin is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bulletin non trouvé"
        )
    
    # Vérifier si l'utilisateur a accès à ce bulletin
    user_roles = token.get("roles", [])
    
    # Si l'utilisateur est un parent, vérifier que c'est son enfant
    # Note: Dans un système réel, il faudrait vérifier la relation parent-enfant
    is_parent = "parent" in user_roles
    if is_parent:
        # Logique pour vérifier que l'élève est bien l'enfant de ce parent
        # Cette vérification nécessiterait un appel au service des utilisateurs
        pass
    
    # Si le bulletin n'est pas publié, seuls les enseignants et admin peuvent le voir
    allowed_roles = ["enseignant", "titulaire", "directeur_etudes", "prefet", "admin", "super_admin"]
    if not bulletin.est_publie and not any(role in allowed_roles for role in user_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce bulletin n'est pas encore publié"
        )
    
    # Vérifier en temps réel si l'élève est en règle avec ses frais scolaires
    access_token = token.get("access_token", "")
    verification_result = None
    
    # Pour les parents et élèves, on vérifie le statut de paiement
    if any(role in ["parent", "eleve"] for role in user_roles):
        # Vérifier le statut de paiement en temps réel
        verification_result = await verifier_eleve_en_regle(bulletin.eleve_id, access_token)
        est_en_regle = verification_result.get("est_en_regle", True)  # Par défaut, permettre l'accès
        
        # Mettre à jour le bulletin si le statut a changé
        if bulletin.est_frais_scolaire_paye != est_en_regle:
            bulletin.est_frais_scolaire_paye = est_en_regle
            await db.commit()
            logger.info(f"Statut de paiement mis à jour pour bulletin {bulletin_id}, élève {bulletin.eleve_id}: {est_en_regle}")
        
        # Si une erreur s'est produite lors de la vérification
        if verification_result.get("erreur", False):
            # Logger l'erreur mais ne pas bloquer l'accès (politique du service)
            logger.warning(
                f"Erreur lors de la vérification du statut de paiement pour l'élève {bulletin.eleve_id}: "
                f"{verification_result.get('erreur_type', 'inconnu')} - {verification_result.get('message', '')}")
            
            # On peut ajouter une note dans la réponse pour indiquer que le statut est incertain
            if verification_result.get("erreur_type") == "service_indisponible":
                logger.error(f"Service de comptabilité indisponible lors de la vérification pour l'élève {bulletin.eleve_id}")
    
        # Si les frais scolaires ne sont pas payés, ne pas montrer les notes pour les parents/élèves
        if not est_en_regle:
            message = "Les frais scolaires doivent être payés pour accéder aux résultats"
            
            # Ajouter les détails des factures si disponibles
            if verification_result and "factures" in verification_result and verification_result["factures"]:
                factures = verification_result["factures"]
                factures_info = []
                
                for facture in factures:
                    facture_num = facture.get("id", "?")
                    montant = facture.get("montant_restant", facture.get("montant_total", 0))
                    date = facture.get("date_echeance", "Non spécifiée")
                    factures_info.append(f"Facture {facture_num}: {montant} (échéance: {date})")
                
                if factures_info:
                    message += ". Factures en attente: " + ", ".join(factures_info)
            
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=message
            )
    
    # Récupérer les résultats par cours
    resultats_query = select(ResultatCours).filter(ResultatCours.bulletin_id == bulletin_id)
    resultats_result = await db.execute(resultats_query)
    resultats_cours = resultats_result.scalars().all()
    
    # Simuler la récupération des informations d'élève, classe et période
    # Dans un système réel, ces informations proviendraient d'appels API au service des écoles
    eleve_nom = f"Élève {bulletin.eleve_id}"  # Placeholder
    eleve_matricule = f"MATR-{bulletin.eleve_id}"  # Placeholder
    classe_nom = f"Classe {bulletin.classe_id}"  # Placeholder
    
    # Récupérer le nom de la période
    periode_query = select(Periode).filter(Periode.id == bulletin.periode_id)
    periode_result = await db.execute(periode_query)
    periode = periode_result.scalar_one_or_none()
    periode_nom = periode.nom if periode else f"Période {bulletin.periode_id}"  # Fallback
    
    # Créer l'objet de réponse détaillé
    response = {
        **bulletin.__dict__,
        "eleve_nom": eleve_nom,
        "eleve_matricule": eleve_matricule,
        "classe_nom": classe_nom,
        "periode_nom": periode_nom,
        "resultats_cours": [resultat.__dict__ for resultat in resultats_cours]
    }
    
    return response

@router.put("/{bulletin_id}", response_model=BulletinSchema)
async def update_bulletin(
    bulletin_id: int = Path(..., description="ID du bulletin"),
    bulletin_update: BulletinUpdate = Depends(),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """
    Met à jour un bulletin
    Nécessite le rôle de titulaire ou supérieur
    """
    query = select(Bulletin).filter(Bulletin.id == bulletin_id)
    result = await db.execute(query)
    db_bulletin = result.scalar_one_or_none()
    
    if db_bulletin is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bulletin non trouvé"
        )
    
    # Vérifier les permissions selon le statut du bulletin
    user_roles = token.get("roles", [])
    
    # Une fois le bulletin publié, seul le directeur des études peut le modifier
    allowed_roles = ["directeur_etudes", "prefet", "admin", "super_admin"]
    if db_bulletin.est_publie and not any(role in allowed_roles for role in user_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce bulletin est déjà publié et ne peut être modifié que par le directeur des études"
        )
    
    # Mise à jour des champs
    update_data = bulletin_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_bulletin, key, value)
    
    try:
        await db.commit()
        await db.refresh(db_bulletin)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(db_bulletin.tenant_id, "bulletins*")
        
        # Si le bulletin est publié, envoyer une notification
        if update_data.get("est_publie", False) and db_bulletin.est_publie:
            await publish_message(
                "bulletin.publie",
                {
                    "bulletin_id": db_bulletin.id,
                    "eleve_id": db_bulletin.eleve_id,
                    "classe_id": db_bulletin.classe_id,
                    "periode_id": db_bulletin.periode_id,
                    "moyenne_generale": db_bulletin.moyenne_generale,
                    "rang": db_bulletin.rang,
                    "mention": db_bulletin.mention,
                    "est_frais_scolaire_paye": db_bulletin.est_frais_scolaire_paye
                },
                db_bulletin.tenant_id
            )
        
        return db_bulletin
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la mise à jour d'un bulletin: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la mise à jour du bulletin"
        )

@router.post("/resultats-cours", response_model=ResultatCoursSchema, status_code=status.HTTP_201_CREATED)
async def create_resultat_cours(
    resultat: ResultatCoursCreate,
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """
    Crée un nouveau résultat de cours pour un bulletin
    Nécessite le rôle de titulaire ou supérieur
    """
    # Vérifier que le bulletin existe
    bulletin_query = select(Bulletin).filter(Bulletin.id == resultat.bulletin_id)
    bulletin_result = await db.execute(bulletin_query)
    db_bulletin = bulletin_result.scalar_one_or_none()
    
    if db_bulletin is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bulletin non trouvé"
        )
    
    # Vérifier si un résultat existe déjà pour ce cours
    existing_query = select(ResultatCours).filter(
        ResultatCours.bulletin_id == resultat.bulletin_id,
        ResultatCours.cours_id == resultat.cours_id
    )
    existing_result = await db.execute(existing_query)
    existing_resultat = existing_result.scalar_one_or_none()
    
    if existing_resultat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Un résultat existe déjà pour ce cours dans ce bulletin"
        )
    
    try:
        # Création du nouveau résultat
        db_resultat = ResultatCours(**resultat.dict())
        db.add(db_resultat)
        await db.commit()
        await db.refresh(db_resultat)
        
        # Invalider le cache pour ce tenant
        await invalidate_cache_for_tenant(resultat.tenant_id, "bulletins*")
        
        return db_resultat
    except Exception as e:
        await db.rollback()
        logger.error(f"Erreur lors de la création d'un résultat de cours: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur lors de la création du résultat de cours"
        )

@router.post("/generer-bulletin/{periode_id}/{classe_id}", status_code=status.HTTP_202_ACCEPTED)
async def generer_bulletins(
    periode_id: int = Path(..., description="ID de la période"),
    classe_id: int = Path(..., description="ID de la classe"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """
    Génère les bulletins pour tous les élèves d'une classe pour une période donnée
    Calcule automatiquement les moyennes, les rangs et les mentions
    Nécessite le rôle de titulaire ou supérieur
    """
    # Vérifier que la période existe
    db_periode = db.query(Periode).filter(Periode.id == periode_id).first()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Cette fonction serait normalement asynchrone et traiterait:
    # 1. Récupération de tous les élèves de la classe
    # 2. Pour chaque élève, calcul des résultats par cours
    # 3. Calcul de la moyenne générale, du rang et de la mention
    # 4. Création ou mise à jour du bulletin
    
    # Ici, nous publions simplement une tâche asynchrone
    await publish_message(
        "evaluation.generer_bulletins",
        {
            "periode_id": periode_id,
            "classe_id": classe_id,
            "user_id": token.get("user_id"),
            "timestamp": db.func.now().isoformat()
        },
        db_periode.tenant_id
    )
    
    return {
        "status": "accepted",
        "message": "Génération des bulletins en cours",
        "periode_id": periode_id,
        "classe_id": classe_id
    }

@router.post("/calculer-rangs/{periode_id}", status_code=status.HTTP_202_ACCEPTED)
async def calculer_rangs(
    periode_id: int = Path(..., description="ID de la période"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(titulaire_or_higher)
):
    """
    Calcule les rangs des élèves pour tous les bulletins d'une période donnée
    Nécessite le rôle de titulaire ou supérieur
    """
    # Vérifier que la période existe
    db_periode = db.query(Periode).filter(Periode.id == periode_id).first()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Cette fonction serait normalement asynchrone et traiterait:
    # 1. Récupération de tous les bulletins de la période
    # 2. Regroupement par classe
    # 3. Pour chaque classe, tri des élèves par moyenne générale
    # 4. Attribution des rangs
    # 5. Mise à jour des bulletins
    
    # Ici, nous publions simplement une tâche asynchrone
    await publish_message(
        "evaluation.calculer_rangs",
        {
            "periode_id": periode_id,
            "user_id": token.get("user_id"),
            "timestamp": db.func.now().isoformat()
        },
        db_periode.tenant_id
    )
    
    return {
        "status": "accepted",
        "message": "Calcul des rangs en cours",
        "periode_id": periode_id
    }

@router.post("/publier-bulletins/{periode_id}", status_code=status.HTTP_202_ACCEPTED)
async def publier_bulletins(
    periode_id: int = Path(..., description="ID de la période"),
    classe_id: Optional[int] = Query(None, description="ID de la classe (optionnel)"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(directeur_etudes_or_higher)
):
    """
    Publie les bulletins pour une période donnée
    Si classe_id est fourni, publie uniquement les bulletins de cette classe
    Nécessite le rôle de directeur des études ou supérieur
    """
    # Vérifier que la période existe
    db_periode = db.query(Periode).filter(Periode.id == periode_id).first()
    
    if db_periode is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Période non trouvée"
        )
    
    # Cette fonction serait normalement asynchrone et traiterait:
    # 1. Mise à jour du statut de la période à PUBLIEE
    # 2. Publication de tous les bulletins de la période (ou de la classe spécifiée)
    # 3. Envoi de notifications aux parents/élèves
    
    # Ici, nous publions simplement une tâche asynchrone
    message_data = {
        "periode_id": periode_id,
        "user_id": token.get("user_id"),
        "timestamp": db.func.now().isoformat()
    }
    
    if classe_id:
        message_data["classe_id"] = classe_id
    
    await publish_message(
        "evaluation.publier_bulletins",
        message_data,
        db_periode.tenant_id
    )
    
    return {
        "status": "accepted",
        "message": f"Publication des bulletins en cours pour la période {db_periode.nom}",
        "periode_id": periode_id,
        "classe_id": classe_id
    }

@router.get("/eleve/{eleve_id}/annee/{annee_scolaire_id}", response_model=List[BulletinSchema])
@tenant_aware_cache(expire=300)
async def get_bulletins_eleve_annee(
    eleve_id: int = Path(..., description="ID de l'élève"),
    annee_scolaire_id: int = Path(..., description="ID de l'année scolaire"),
    db: AsyncSession = Depends(get_async_db),
    token: dict = Depends(verify_token)
):
    """
    Récupère tous les bulletins d'un élève pour une année scolaire donnée
    """
    # Récupérer les périodes de l'année scolaire
    periodes = db.query(Periode).filter(Periode.annee_scolaire_id == annee_scolaire_id).all()
    periode_ids = [p.id for p in periodes]
    
    if not periode_ids:
        return []
    
    # Récupérer les bulletins de l'élève pour ces périodes
    bulletins = db.query(Bulletin).filter(
        Bulletin.eleve_id == eleve_id,
        Bulletin.periode_id.in_(periode_ids)
    ).order_by(Bulletin.periode_id).all()
    
    # Vérifier les permissions pour chaque bulletin
    user_roles = token.get("roles", [])
    
    # Si l'utilisateur est un parent ou un élève, vérifier les conditions d'accès
    if any(role in ["parent", "eleve"] for role in user_roles):
        # Vérifier que les bulletins sont publiés et les frais scolaires payés
        bulletins = [
            b for b in bulletins 
            if b.est_publie and b.est_frais_scolaire_paye
        ]
    
    return bulletins
