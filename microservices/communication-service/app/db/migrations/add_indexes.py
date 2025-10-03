"""
Script de migration pour ajouter des index aux tables de la base de données.
Ces index améliorent significativement les performances des requêtes fréquentes.
"""
import asyncio
import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
import os

logger = logging.getLogger("migration")

# Configuration de base de données
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "5432")
DB_USER = os.environ.get("DB_USER", "postgres")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "postgres")
DB_NAME = os.environ.get("DB_NAME", "communication")
DEFAULT_TENANT_ID = os.environ.get("DEFAULT_TENANT_ID", "default")

# URL de connexion à la base de données
DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"


async def add_indexes():
    """
    Ajoute des index aux tables principales pour améliorer les performances des requêtes.
    """
    logger.info("Création d'index pour optimiser les performances...")
    
    # Connexion à la base de données
    engine = create_async_engine(DATABASE_URL)
    
    # Liste des requêtes SQL pour créer les index
    index_queries = [
        # Index pour la table des événements
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_tenant_id 
        ON evenements_scolaires (tenant_id);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_type_evenement 
        ON evenements_scolaires (type_evenement);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_date_debut 
        ON evenements_scolaires (date_debut);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_date_fin 
        ON evenements_scolaires (date_fin);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_lieu 
        ON evenements_scolaires USING gin (to_tsvector('french', lieu));
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_organisateur 
        ON evenements_scolaires USING gin (to_tsvector('french', organisateur));
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_evenements_scolaires_mots_cles 
        ON evenements_scolaires USING gin (mots_cles);
        """,
        
        # Index pour la table des communications
        """
        CREATE INDEX IF NOT EXISTS idx_communications_tenant_id 
        ON communications (tenant_id);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_communications_expediteur_id 
        ON communications (expediteur_id);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_communications_type 
        ON communications (type);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_communications_statut 
        ON communications (statut);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_communications_titre 
        ON communications USING gin (to_tsvector('french', titre));
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_communications_date_creation 
        ON communications (date_creation);
        """,
        
        # Index pour les tables de liaison
        """
        CREATE INDEX IF NOT EXISTS idx_destinataires_communication_communication_id 
        ON destinataires_communication (communication_id);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_pieces_jointes_communication_communication_id 
        ON pieces_jointes_communication (communication_id);
        """
    ]
    
    # Exécution des requêtes de création d'index
    try:
        async with engine.begin() as conn:
            for query in index_queries:
                logger.info(f"Exécution de: {query.strip()}")
                await conn.execute(text(query))
            
        logger.info("Création des index terminée avec succès.")
        
    except Exception as e:
        logger.error(f"Erreur lors de la création des index: {str(e)}")
        raise
    finally:
        await engine.dispose()


async def main():
    """
    Fonction principale qui exécute les migrations.
    """
    # Configuration du logger
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    await add_indexes()


if __name__ == "__main__":
    asyncio.run(main())
