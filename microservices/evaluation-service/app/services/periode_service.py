"""Service de gestion des périodes académiques.

Ce module implémente la logique métier pour:
- La création et gestion des périodes académiques
- La clôture et publication des périodes
- La vérification des statuts et transitions entre les phases
"""
import logging
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any

from sqlalchemy import func, and_, or_, desc, exists
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError

from app.models.evaluation_new import Periode, StatutPeriode
from app.utils.notifications import notify_periode_status_changed

# Configuration du logger
logger = logging.getLogger("evaluation-service.periode-service")

# Statuts ordonnés pour valider les transitions
STATUT_ORDRE = {
    StatutPeriode.EN_COURS: 0,
    StatutPeriode.REMISE_NOTES: 1,
    StatutPeriode.VERIFICATION: 2,
    StatutPeriode.VALIDATION: 3,
    StatutPeriode.CLOTUREE: 4,
    StatutPeriode.PUBLIEE: 5
}


async def create_periode(
    db: Session,
    ecole_id: int,
    annee_scolaire_id: int,
    nom: str,
    description: str,
    date_debut: date,
    date_fin: date,
    est_semestre: bool,
    numero: int,
    cree_par: int,
    tenant_id: str
) -> Periode:
    """Crée une nouvelle période académique.
    
    Args:
        db: Session de base de données
        ecole_id: ID de l'école
        annee_scolaire_id: ID de l'année scolaire
        nom: Nom de la période
        description: Description de la période
        date_debut: Date de début de la période
        date_fin: Date de fin de la période
        est_semestre: Si la période est un semestre
        numero: Numéro de la période (1-4 pour périodes, 1-2 pour semestres)
        cree_par: ID de l'utilisateur créant la période
        tenant_id: ID du tenant
        
    Returns:
        La période créée
        
    Raises:
        ValueError: Si une période avec le même nom/numéro existe déjà pour l'année scolaire
    """
    # Vérifier si une période avec le même nom existe déjà
    existing = db.query(Periode).filter(
        Periode.ecole_id == ecole_id,
        Periode.annee_scolaire_id == annee_scolaire_id,
        Periode.nom == nom
    ).first()
    
    if existing:
        raise ValueError(f"Une période nommée '{nom}' existe déjà pour cette année scolaire")
    
    # Vérifier si une période avec le même numéro existe déjà
    existing_num = db.query(Periode).filter(
        Periode.ecole_id == ecole_id,
        Periode.annee_scolaire_id == annee_scolaire_id,
        Periode.est_semestre == est_semestre,
        Periode.numero == numero
    ).first()
    
    if existing_num:
        raise ValueError(f"Une période avec le numéro {numero} existe déjà pour cette année scolaire")
    
    # Créer la nouvelle période
    periode = Periode(
        ecole_id=ecole_id,
        annee_scolaire_id=annee_scolaire_id,
        nom=nom,
        description=description,
        date_debut=date_debut,
        date_fin=date_fin,
        est_semestre=est_semestre,
        numero=numero,
        statut=StatutPeriode.EN_COURS,
        date_cloture=None,
        cree_par=cree_par,
        tenant_id=tenant_id,
        date_creation=datetime.now(),
        date_modification=datetime.now()
    )
    
    try:
        db.add(periode)
        db.commit()
        db.refresh(periode)
        return periode
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la création de la période: {str(e)}")
        raise


async def get_periodes(
    db: Session,
    ecole_id: Optional[int] = None,
    annee_scolaire_id: Optional[int] = None,
    est_semestre: Optional[bool] = None,
    statut: Optional[StatutPeriode] = None,
    skip: int = 0,
    limit: int = 100
) -> List[Periode]:
    """Récupère la liste des périodes filtrées selon les critères.
    
    Args:
        db: Session de base de données
        ecole_id: Filtre par ID d'école
        annee_scolaire_id: Filtre par ID d'année scolaire
        est_semestre: Filtre par type (période ou semestre)
        statut: Filtre par statut
        skip: Nombre d'éléments à sauter
        limit: Nombre maximum d'éléments à retourner
        
    Returns:
        Liste des périodes correspondant aux critères
    """
    query = db.query(Periode)
    
    # Appliquer les filtres
    if ecole_id:
        query = query.filter(Periode.ecole_id == ecole_id)
    
    if annee_scolaire_id:
        query = query.filter(Periode.annee_scolaire_id == annee_scolaire_id)
    
    if est_semestre is not None:
        query = query.filter(Periode.est_semestre == est_semestre)
    
    if statut:
        query = query.filter(Periode.statut == statut)
    
    # Trier par année scolaire (desc), est_semestre, numéro
    query = query.order_by(
        desc(Periode.annee_scolaire_id),
        Periode.est_semestre,
        Periode.numero
    )
    
    # Appliquer la pagination
    query = query.offset(skip).limit(limit)
    
    return query.all()


async def get_periode_by_id(db: Session, periode_id: int) -> Optional[Periode]:
    """Récupère une période par son ID.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        
    Returns:
        La période si elle existe, None sinon
    """
    return db.query(Periode).filter(Periode.id == periode_id).first()


async def update_periode_statut(
    db: Session,
    periode_id: int,
    nouveau_statut: StatutPeriode,
    user_id: int
) -> Periode:
    """Met à jour le statut d'une période.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        nouveau_statut: Nouveau statut de la période
        user_id: ID de l'utilisateur effectuant la mise à jour
        
    Returns:
        La période mise à jour
        
    Raises:
        ValueError: Si la période n'existe pas ou si la transition de statut est invalide
    """
    # Récupérer la période
    periode = await get_periode_by_id(db, periode_id)
    if not periode:
        raise ValueError("Période non trouvée")
    
    # Vérifier que la transition est valide
    if STATUT_ORDRE[nouveau_statut] <= STATUT_ORDRE[periode.statut]:
        raise ValueError(f"Transition de statut invalide: {periode.statut} -> {nouveau_statut}")
    
    # Mettre à jour le statut
    ancien_statut = periode.statut
    periode.statut = nouveau_statut
    periode.date_modification = datetime.now()
    
    # Si le statut est CLOTUREE, définir la date de clôture
    if nouveau_statut == StatutPeriode.CLOTUREE:
        periode.date_cloture = date.today()
    
    try:
        db.commit()
        db.refresh(periode)
        
        # Notifier du changement de statut
        await notify_periode_status_changed(
            periode_id=periode.id,
            ecole_id=periode.ecole_id,
            ancien_statut=ancien_statut,
            nouveau_statut=nouveau_statut,
            modifie_par=user_id
        )
        
        return periode
    except Exception as e:
        db.rollback()
        logger.error(f"Erreur lors de la mise à jour du statut de la période: {str(e)}")
        raise


async def get_periode_active(db: Session, ecole_id: int) -> Optional[Periode]:
    """Récupère la période active actuelle pour une école.
    
    Args:
        db: Session de base de données
        ecole_id: ID de l'école
        
    Returns:
        La période active si elle existe, None sinon
    """
    today = date.today()
    
    return db.query(Periode).filter(
        Periode.ecole_id == ecole_id,
        Periode.date_debut <= today,
        Periode.date_fin >= today,
        Periode.statut.in_([
            StatutPeriode.EN_COURS,
            StatutPeriode.REMISE_NOTES,
            StatutPeriode.VERIFICATION,
            StatutPeriode.VALIDATION
        ])
    ).order_by(Periode.date_debut.desc()).first()


async def can_modify_notes(db: Session, periode_id: int) -> bool:
    """Vérifie si les notes peuvent être modifiées pour une période.
    
    Args:
        db: Session de base de données
        periode_id: ID de la période
        
    Returns:
        True si les notes peuvent être modifiées, False sinon
    """
    periode = await get_periode_by_id(db, periode_id)
    if not periode:
        return False
    
    # Les notes peuvent être modifiées dans les états suivants
    return periode.statut in [
        StatutPeriode.EN_COURS,
        StatutPeriode.REMISE_NOTES,
        StatutPeriode.VERIFICATION,
        StatutPeriode.VALIDATION
    ]
