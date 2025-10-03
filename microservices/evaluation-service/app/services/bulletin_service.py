"""Service de gestion des bulletins scolaires.

Ce module implémente la logique métier pour:
- La création et la mise à jour des bulletins
- Le calcul des moyennes et des rangs
- La génération automatique des bulletins par classe
- La publication des bulletins aux parents
"""
import logging
from datetime import datetime, date
from typing import List, Optional, Dict, Any

from sqlalchemy import func, case, and_, or_, desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.exc import IntegrityError

from app.models.evaluation import (
    Bulletin, ResultatCours, Periode, Note, Evaluation, StatutPeriode
)
from app.schemas.evaluation import (
    Bulletin as BulletinSchema,
    BulletinCreate,
    BulletinUpdate,
    BulletinDetail,
    ResultatCours as ResultatCoursSchema,
    ResultatCoursCreate
)
from app.utils.paiement import verifier_eleve_en_regle, get_factures_non_payees

# Configuration du logger
logger = logging.getLogger("evaluation-service.bulletin-service")


async def create_new_bulletin(
    db: Session,
    bulletin_data: BulletinCreate,
    user_id: int
) -> Bulletin:
    """Crée un nouveau bulletin pour un élève.
    
    Args:
        db: Session de base de données
        bulletin_data: Données du bulletin à créer
        user_id: ID de l'utilisateur créant le bulletin
        
    Returns:
        Le bulletin créé
        
    Raises:
        ValueError: Si un bulletin existe déjà pour cet élève et cette période
    """
    # Vérifier si un bulletin existe déjà
    existing_bulletin = db.query(Bulletin).filter(
        Bulletin.eleve_id == bulletin_data.eleve_id,
        Bulletin.periode_id == bulletin_data.periode_id
    ).first()
    
    if existing_bulletin:
        raise ValueError("Un bulletin existe déjà pour cet élève et cette période")
    
    # Créer le nouveau bulletin
    new_bulletin = Bulletin(
        eleve_id=bulletin_data.eleve_id,
        classe_id=bulletin_data.classe_id,
        periode_id=bulletin_data.periode_id,
        annee_scolaire_id=bulletin_data.annee_scolaire_id,
        moyenne_generale=bulletin_data.moyenne_generale,
        rang=bulletin_data.rang,
        commentaire_general=bulletin_data.commentaire_general,
        mention=bulletin_data.mention,
        est_publie=False,
        date_creation=datetime.now(),
        cree_par=user_id
    )
    
    try:
        db.add(new_bulletin)
        db.commit()
        db.refresh(new_bulletin)
        return new_bulletin
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création du bulletin: {str(e)}")
        raise


async def get_bulletin_by_id(
    db: AsyncSession, 
    bulletin_id: int, 
    with_details: bool = True
) -> Dict[str, Any]:
    """Récupère un bulletin par son ID avec les détails des résultats par cours.
    
    Args:
        db: Session de base de données
        bulletin_id: ID du bulletin à récupérer
        with_details: Si True, inclut les détails des résultats par cours
        
    Returns:
        Le bulletin avec ses détails
        
    Raises:
        ValueError: Si le bulletin n'existe pas
    """
    # Récupérer le bulletin avec joinedload pour éviter DetachedInstanceError
    query = select(Bulletin).options(
        joinedload(Bulletin.periode),
        selectinload(Bulletin.resultats_cours)
    ).where(Bulletin.id == bulletin_id)
    result = await db.execute(query)
    bulletin = result.scalar_one_or_none()
    
    if not bulletin:
        raise ValueError("Bulletin non trouvé")
    
    # Créer la réponse de base
    response = {
        "id": bulletin.id,
        "eleve_id": bulletin.eleve_id,
        "eleve_nom": f"Élève {bulletin.eleve_id}",  # Placeholder - à récupérer via API school-service
        "classe_id": bulletin.classe_id,
        "classe_nom": f"Classe {bulletin.classe_id}",  # Placeholder - à récupérer via API school-service
        "periode_id": bulletin.periode_id,
        "periode_nom": bulletin.periode.nom if bulletin.periode else f"Période {bulletin.periode_id}",
        "moyenne_generale": bulletin.moyenne_generale,
        "rang": bulletin.rang,
        "commentaire_titulaire": bulletin.commentaire_titulaire,
        "commentaire_direction": bulletin.commentaire_direction,
        "mention": bulletin.mention,
        "est_publie": bulletin.est_publie,
        "est_frais_scolaire_paye": bulletin.est_frais_scolaire_paye,
        "cree_le": bulletin.cree_le,
        "modifie_le": bulletin.modifie_le
    }
    
    # Si with_details, ajouter les résultats par cours
    if with_details:
        # Utiliser les résultats déjà chargés avec selectinload
        resultats = bulletin.resultats_cours
        
        # Vérifier si l'élève est en règle avec les frais scolaires
        est_en_regle = await verifier_eleve_en_regle(bulletin.eleve_id)
        
        # Si pas en règle, masquer les résultats
        if not est_en_regle:
            response["resultats"] = []
            response["est_frais_scolaire_paye"] = False
            response["factures_non_payees"] = await get_factures_non_payees(bulletin.eleve_id)
        else:
            response["resultats"] = [
                {
                    "id": r.id,
                    "cours_id": r.cours_id,
                    "cours_nom": r.cours.nom,
                    "moyenne": r.moyenne,
                    "rang": r.rang,
                    "commentaire": r.commentaire
                }
                for r in resultats
            ]
            response["est_frais_scolaire_paye"] = True
            response["factures_non_payees"] = []
    
    return response


async def calculate_class_rankings(
    db: Session,
    periode_id: int,
    classe_id: Optional[int] = None
) -> int:
    """Calcule les rangs des élèves pour tous les bulletins d'une période.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        classe_id: ID de la classe (optionnel, si fourni calcule uniquement pour cette classe)
        
    Returns:
        Nombre de bulletins mis à jour
    """
    # Requête de base pour récupérer les bulletins
    query = db.query(Bulletin).filter(Bulletin.periode_id == periode_id)
    
    # Filtrer par classe si spécifié
    if classe_id:
        query = query.filter(Bulletin.classe_id == classe_id)
    
    # Récupérer les bulletins triés par moyenne (descendant)
    bulletins = query.order_by(desc(Bulletin.moyenne_generale)).all()
    
    # Grouper par classe
    classes = {}
    for bulletin in bulletins:
        if bulletin.classe_id not in classes:
            classes[bulletin.classe_id] = []
        classes[bulletin.classe_id].append(bulletin)
    
    # Mettre à jour les rangs par classe
    count = 0
    for classe_bulletins in classes.values():
        for i, bulletin in enumerate(classe_bulletins):
            bulletin.rang = i + 1
            count += 1
    
    # Sauvegarder les modifications
    db.commit()
    
    return count


async def publish_bulletins_for_period(
    db: Session,
    periode_id: int,
    classe_id: Optional[int] = None,
    user_id: int
) -> int:
    """Publie les bulletins pour une période donnée.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        classe_id: ID de la classe (optionnel)
        user_id: ID de l'utilisateur publiant les bulletins
        
    Returns:
        Nombre de bulletins publiés
        
    Raises:
        ValueError: Si la période n'est pas clôturée
    """
    # Vérifier que la période est clôturée
    periode = db.query(Periode).filter(Periode.id == periode_id).first()
    if not periode or periode.statut != StatutPeriode.CLOTUREE:
        raise ValueError("La période doit être clôturée avant de publier les bulletins")
    
    # Requête de base pour récupérer les bulletins
    query = db.query(Bulletin).filter(
        Bulletin.periode_id == periode_id,
        Bulletin.est_publie == False
    )
    
    # Filtrer par classe si spécifié
    if classe_id:
        query = query.filter(Bulletin.classe_id == classe_id)
    
    # Récupérer les bulletins non publiés
    bulletins = query.all()
    
    # Mettre à jour les bulletins
    for bulletin in bulletins:
        bulletin.est_publie = True
        bulletin.date_publication = datetime.now()
        
        # Vérifier si l'élève est en règle avant de notifier
        try:
            est_en_regle = await verifier_eleve_en_regle(bulletin.eleve_id)
            if est_en_regle:
                # Envoyer notification via communication-service
                from app.utils.communication_service import publish_message
                await publish_message(
                    "bulletin.publie",
                    {
                        "bulletin_id": bulletin.id,
                        "eleve_id": bulletin.eleve_id,
                        "periode_id": periode_id,
                        "moyenne_generale": bulletin.moyenne_generale,
                        "rang": bulletin.rang,
                        "mention": bulletin.mention
                    },
                    bulletin.tenant_id
                )
        except Exception as e:
            logger.warning(f"Impossible de notifier la publication du bulletin: {str(e)}")
    
    # Sauvegarder les modifications
    db.commit()
    
    return len(bulletins)


async def generate_bulletins_for_class(
    db: Session,
    periode_id: int,
    classe_id: int,
    user_id: int
) -> int:
    """Génère automatiquement les bulletins pour tous les élèves d'une classe.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        classe_id: ID de la classe
        user_id: ID de l'utilisateur générant les bulletins
        
    Returns:
        Nombre de bulletins créés
        
    Raises:
        ValueError: Si la période n'existe pas
    """
    # Vérifier que la période existe
    periode = db.query(Periode).filter(Periode.id == periode_id).first()
    if not periode:
        raise ValueError("Période non trouvée")
    
    # Récupérer les élèves de la classe
    eleves = db.query("Eleve").filter("Eleve.classe_id" == classe_id).all()
    
    # Récupérer l'année scolaire de la période
    annee_scolaire_id = periode.annee_scolaire_id
    
    # Compter les bulletins créés
    count = 0
    
    for eleve in eleves:
        # Vérifier si un bulletin existe déjà
        existing = db.query(Bulletin).filter(
            Bulletin.eleve_id == eleve.id,
            Bulletin.periode_id == periode_id
        ).first()
        
        if existing:
            continue
        
        # Calculer la moyenne générale
        moyenne_query = db.query(func.avg(Note.valeur).label("moyenne")).filter(
            Note.eleve_id == eleve.id,
            Note.evaluation.has(Evaluation.periode_id == periode_id)
        )
        
        moyenne_result = moyenne_query.first()
        moyenne = round(moyenne_result.moyenne, 2) if moyenne_result.moyenne else 0
        
        # Déterminer la mention
        mention = "Insuffisant"
        if moyenne >= 90:
            mention = "Excellent"
        elif moyenne >= 80:
            mention = "Très Bien"
        elif moyenne >= 70:
            mention = "Bien"
        elif moyenne >= 60:
            mention = "Assez Bien"
        elif moyenne >= 50:
            mention = "Suffisant"
        
        # Créer le bulletin
        new_bulletin = Bulletin(
            eleve_id=eleve.id,
            classe_id=classe_id,
            periode_id=periode_id,
            annee_scolaire_id=annee_scolaire_id,
            moyenne_generale=moyenne,
            rang=0,  # sera calculé après
            commentaire_general="",
            mention=mention,
            est_publie=False,
            date_creation=datetime.now(),
            cree_par=user_id
        )
        
        db.add(new_bulletin)
        count += 1
    
    # Sauvegarder les bulletins
    db.commit()
    
    # Calculer les rangs
    await calculate_class_rankings(db, periode_id, classe_id)
    
    return count
