"""
Script pour créer des index optimisés pour la base de données du service de communication.
Ces index améliorent les performances des requêtes fréquentes.
"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import logging

# Configuration du logger
logger = logging.getLogger("communication-service.db")

async def create_performance_indexes(db: AsyncSession):
    """
    Crée les index optimisés pour les tables du service de communication.
    
    Args:
        db: Session de base de données asynchrone
    """
    # Liste des index à créer
    # Format: (nom_index, table, colonnes, where)
    indexes = [
        # Index pour les requêtes de communication par expéditeur
        ("idx_communication_expediteur", "communications", "expediteur_id", None),
        
        # Index pour les recherches par type de communication
        ("idx_communication_type", "communications", "type", None),
        
        # Index pour filtrer par statut
        ("idx_communication_statut", "communications", "statut", None),
        
        # Index composé pour recherches complexes
        ("idx_communication_exp_type_statut", "communications", 
         "expediteur_id, type, statut", None),
        
        # Index pour les communications par date d'envoi
        ("idx_communication_date_envoi", "communications", "date_envoi", None),
        
        # Index pour les communications par tenant
        ("idx_communication_tenant", "communications", "tenant_id", None),
        
        # Index pour les messages par conversation
        ("idx_message_conversation", "messages_directs", "conversation_id", None),
        
        # Index pour les notifications par type
        ("idx_notification_type", "notifications", "type_notification", None),
        
        # Index pour les notifications par source
        ("idx_notification_source", "notifications", "source_id, source_type", None),
        
        # Index pour les préférences par utilisateur
        ("idx_preference_utilisateur", "preferences_notification", "utilisateur_id", None),
        
        # Index pour les réceptions par destinataire
        ("idx_reception_destinataire", "receptions_communication", "destinataire_id", None),
        
        # Index pour les réceptions non lues
        ("idx_reception_non_lu", "receptions_communication", "est_lu", "WHERE est_lu = false"),
        
        # Index pour les événements par date
        ("idx_evenement_dates", "evenements_scolaires", "date_debut, date_fin", None),
        
        # Index pour les pièces jointes par communication
        ("idx_pieces_jointes_communication", "pieces_jointes_communication", 
         "communication_id", None),
    ]
    
    # Créer chaque index s'il n'existe pas déjà
    for idx_name, table, columns, where_clause in indexes:
        where_sql = where_clause or ""
        try:
            # Vérifier si l'index existe déjà
            exists_query = text(f"""
                SELECT 1 FROM pg_indexes 
                WHERE indexname = '{idx_name}'
            """)
            
            result = await db.execute(exists_query)
            if result.scalar_one_or_none() is None:
                # Créer l'index s'il n'existe pas
                create_idx_query = text(f"""
                    CREATE INDEX IF NOT EXISTS {idx_name}
                    ON {table} ({columns})
                    {where_sql}
                """)
                
                await db.execute(create_idx_query)
                logger.info(f"Index créé: {idx_name} sur {table}({columns})")
            else:
                logger.info(f"Index {idx_name} existe déjà")
                
        except Exception as e:
            logger.error(f"Erreur lors de la création de l'index {idx_name}: {str(e)}")


async def analyze_slow_queries(db: AsyncSession):
    """
    Analyse les requêtes lentes pour identifier les opportunités d'optimisation.
    
    Args:
        db: Session de base de données asynchrone
    """
    try:
        # Vérifier si pg_stat_statements est activé
        check_extension = text("""
            SELECT 1 FROM pg_extension WHERE extname = 'pg_stat_statements'
        """)
        
        result = await db.execute(check_extension)
        if result.scalar_one_or_none() is None:
            logger.warning("L'extension pg_stat_statements n'est pas activée. "
                          "Les statistiques de requêtes ne sont pas disponibles.")
            return
        
        # Récupérer les requêtes les plus lentes
        slow_queries = text("""
            SELECT query, calls, total_time, mean_time, max_time
            FROM pg_stat_statements
            ORDER BY mean_time DESC
            LIMIT 10
        """)
        
        result = await db.execute(slow_queries)
        queries = result.fetchall()
        
        if queries:
            logger.info("Top 10 des requêtes les plus lentes:")
            for i, q in enumerate(queries, 1):
                logger.info(f"{i}. Temps moyen: {q.mean_time}ms, "
                           f"Appels: {q.calls}, "
                           f"Requête: {q.query[:100]}...")
        else:
            logger.info("Aucune statistique de requête disponible.")
            
    except Exception as e:
        logger.error(f"Erreur lors de l'analyse des requêtes lentes: {str(e)}")


# Fonction à appeler au démarrage de l'application
async def setup_database_optimizations(db: AsyncSession):
    """
    Configure toutes les optimisations de base de données.
    
    Args:
        db: Session de base de données asynchrone
    """
    await create_performance_indexes(db)
    await analyze_slow_queries(db)
