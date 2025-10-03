"""
Script pour initialiser la base de données avec des données par défaut
pour le service de comptabilité
"""
import asyncio
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from datetime import datetime, date
from typing import List

from .database import get_tenant_db_engine, async_sessionmakers
from ..models.comptabilite import (
    ParametrageComptabilite, 
    CategorieFrais,
    AnneeComptable,
    TypeFrais
)

# Configuration du logger
logger = logging.getLogger("comptabilite-service.init_data")

async def create_default_parametrage(session: AsyncSession, tenant_id: str, createur_id: int = 1):
    """
    Crée les paramètres par défaut pour le service de comptabilité
    """
    # Vérifier si des paramètres existent déjà
    query = select(ParametrageComptabilite).where(ParametrageComptabilite.tenant_id == tenant_id)
    result = await session.execute(query)
    existing = result.scalars().first()
    
    if existing:
        logger.info(f"Les paramètres de comptabilité existent déjà pour le tenant {tenant_id}")
        return
    
    # Créer les paramètres par défaut
    parametrage = ParametrageComptabilite(
        prefixe_facture="FAC-",
        prochain_numero_facture=1,
        devise_par_defaut="CDF",
        delai_paiement_jours=30,
        activer_rappels_automatiques=True,
        delai_premier_rappel_jours=7,
        delai_second_rappel_jours=14,
        delai_dernier_avis_jours=21,
        penalite_retard_defaut=5.0,
        bloquer_notes_si_non_paye=True,
        createur_id=createur_id,
        tenant_id=tenant_id
    )
    
    session.add(parametrage)
    await session.commit()
    
    logger.info(f"Paramètres de comptabilité créés pour le tenant {tenant_id}")

async def create_default_categories_frais(session: AsyncSession, tenant_id: str, createur_id: int = 1):
    """
    Crée les catégories de frais par défaut
    """
    # Vérifier si des catégories existent déjà
    query = select(CategorieFrais).where(CategorieFrais.tenant_id == tenant_id)
    result = await session.execute(query)
    existing = result.scalars().all()
    
    if existing:
        logger.info(f"{len(existing)} catégories de frais existent déjà pour le tenant {tenant_id}")
        return
    
    # Catégories de frais par défaut pour les écoles en RDC
    categories = [
        CategorieFrais(
            nom="Frais de scolarité",
            description="Frais obligatoires pour l'enseignement",
            type_frais=TypeFrais.FRAIS_SCOLARITE,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais d'inscription",
            description="Frais pour l'inscription annuelle",
            type_frais=TypeFrais.FRAIS_INSCRIPTION,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais d'examen",
            description="Frais pour les examens de fin de période",
            type_frais=TypeFrais.FRAIS_EXAMEN,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais de transport",
            description="Frais pour le service de transport scolaire",
            type_frais=TypeFrais.FRAIS_TRANSPORT,
            est_obligatoire=False,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais d'uniforme",
            description="Frais pour l'uniforme scolaire",
            type_frais=TypeFrais.FRAIS_UNIFORME,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais de matériel scolaire",
            description="Frais pour les fournitures et le matériel scolaire",
            type_frais=TypeFrais.FRAIS_MATERIELS,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais d'activités extrascolaires",
            description="Frais pour les activités sportives et culturelles",
            type_frais=TypeFrais.FRAIS_ACTIVITES,
            est_obligatoire=False,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais de bibliothèque",
            description="Frais pour l'accès à la bibliothèque et aux ressources documentaires",
            type_frais=TypeFrais.AUTRE,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        ),
        CategorieFrais(
            nom="Frais de laboratoire",
            description="Frais pour l'utilisation des laboratoires (sciences, informatique)",
            type_frais=TypeFrais.AUTRE,
            est_obligatoire=True,
            est_actif=True,
            createur_id=createur_id,
            tenant_id=tenant_id
        )
    ]
    
    for categorie in categories:
        session.add(categorie)
    
    await session.commit()
    
    logger.info(f"{len(categories)} catégories de frais créées pour le tenant {tenant_id}")

async def create_current_annee_comptable(session: AsyncSession, tenant_id: str, createur_id: int = 1):
    """
    Crée l'année comptable courante
    """
    # Vérifier si une année comptable active existe déjà
    query = select(AnneeComptable).where(
        AnneeComptable.tenant_id == tenant_id,
        AnneeComptable.est_active == True
    )
    result = await session.execute(query)
    existing = result.scalars().first()
    
    if existing:
        logger.info(f"Une année comptable active existe déjà pour le tenant {tenant_id}")
        return
    
    # Année scolaire courante (en fonction de la date actuelle)
    today = date.today()
    if today.month < 9:  # Avant septembre, on est dans l'année scolaire précédente
        annee_debut = today.year - 1
    else:
        annee_debut = today.year
    
    annee_scolaire = f"{annee_debut}-{annee_debut + 1}"
    
    # Créer l'année comptable
    annee_comptable = AnneeComptable(
        annee_scolaire=annee_scolaire,
        date_debut=date(annee_debut, 9, 1),  # 1er septembre
        date_fin=date(annee_debut + 1, 8, 31),  # 31 août
        est_active=True,
        est_cloturee=False,
        createur_id=createur_id,
        tenant_id=tenant_id
    )
    
    session.add(annee_comptable)
    await session.commit()
    
    logger.info(f"Année comptable {annee_scolaire} créée pour le tenant {tenant_id}")

async def init_tenant_data(tenant_id: str, createur_id: int = 1):
    """
    Initialise les données pour un tenant spécifique
    """
    engine = await get_tenant_db_engine(tenant_id)
    
    if tenant_id not in async_sessionmakers:
        async_sessionmakers[tenant_id] = AsyncSession.sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
    
    async_session = async_sessionmakers[tenant_id]
    
    async with async_session() as session:
        # Créer les paramètres par défaut
        await create_default_parametrage(session, tenant_id, createur_id)
        
        # Créer les catégories de frais par défaut
        await create_default_categories_frais(session, tenant_id, createur_id)
        
        # Créer l'année comptable courante
        await create_current_annee_comptable(session, tenant_id, createur_id)
    
    logger.info(f"Initialisation des données terminée pour le tenant {tenant_id}")

async def init_all_tenants(tenants: List[str]):
    """
    Initialise les données pour tous les tenants spécifiés
    """
    for tenant_id in tenants:
        await init_tenant_data(tenant_id)

if __name__ == "__main__":
    # Liste des tenants à initialiser
    tenants = ["default"]
    
    # Exécuter l'initialisation
    asyncio.run(init_all_tenants(tenants))
