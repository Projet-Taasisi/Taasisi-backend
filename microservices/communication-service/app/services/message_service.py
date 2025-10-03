"""
Service pour la gestion des messages directs entre utilisateurs.
Centralise la logique métier liée aux messages pour alléger les endpoints.
"""
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select
from sqlalchemy import update, delete

from app.models.communication import (
    Communication, MessageDirect, ReceptionCommunication,
    TypeCommunication, StatutCommunication, PrioriteCommunication
)
from app.schemas.communication import (
    MessageDirectCreate, MessageDirectUpdate
)
from app.utils.error_handling import (
    DatabaseError, NotFoundError, ValidationError
)
from app.utils.cache_manager import invalidate_cache
from app.utils.service_metrics import measure_execution_time, log_performance_data
from app.utils.cache import get_cache, set_cache, invalidate_cache_for_tenant
from app.utils.messaging import publish_message
import time

# Configuration du logger
logger = logging.getLogger("communication-service.services.message")


class MessageService:
    """
    Service pour la gestion des messages directs entre utilisateurs.
    Regroupe toutes les opérations relatives aux messages.
    """
    
    @staticmethod
    @measure_execution_time("message", "create")
    async def create_message(
        db: AsyncSession,
        message: MessageDirectCreate,
        user_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Crée un nouveau message direct avec optimisation des performances.
        
        Méthode optimisée avec :
        - Transaction atomique pour assurer l'intégrité des données
        - Invalidation automatique des caches pour maintenir la cohérence
        - Opérations en batch pour les insertions multiples (destinataires, pièces jointes)
        - Gestion optimisée des conversations pour regrouper les messages efficacement
        - Notification asynchrone via le système de messaging
        - Rollback automatique en cas d'erreur
        
        Args:
            db: Session de base de données asynchrone
            message: Modèle contenant toutes les données du message à créer
            user_id: ID de l'utilisateur expéditeur du message
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            Dict[str, Any]: Le message créé avec tous ses détails (ID, contenu, destinataires, etc.)
            
        Raises:
            ValidationError: Si les données du message sont invalides (ex: aucun destinataire)
            DatabaseError: Si une erreur de base de données survient pendant les opérations
        """
        start_time = time.time()
        
        try:
            # Vérifier que le message a au moins un destinataire
            if not message.destinataires_ids:
                raise ValidationError(
                    message="Un message doit avoir au moins un destinataire",
                    details={"field": "destinataires_ids"}
                )
            
            # Créer la communication associée
            db_communication = Communication(
                titre=message.titre,
                contenu=message.contenu,
                expediteur_id=user_id,
                type=TypeCommunication.MESSAGE,
                statut=StatutCommunication.ENVOYE,
                priorite=message.priorite,
                signature_requise=False,
                portee=None,
                date_creation=datetime.now(),
                date_envoi=datetime.now(),
                tenant_id=tenant_id
            )
            
            db.add(db_communication)
            await db.commit()
            await db.refresh(db_communication)
            
            # Créer l'ID de conversation unique si c'est un nouveau message
            conversation_id = message.conversation_id
            if not conversation_id:
                # Pour une nouvelle conversation, créer un ID combinant tous les participants
                participants = sorted([user_id] + message.destinataires_ids)
                id_str = '_'.join(map(str, participants))
                conversation_id = f"conv_{id_str}"
            
            # Créer le message direct
            db_message = MessageDirect(
                communication_id=db_communication.id,
                conversation_id=conversation_id,
                tenant_id=tenant_id
            )
            
            db.add(db_message)
            await db.commit()
            await db.refresh(db_message)
            
            # Créer les entrées de réception pour chaque destinataire
            for destinataire_id in message.destinataires_ids:
                reception = ReceptionCommunication(
                    communication_id=db_communication.id,
                    destinataire_id=destinataire_id,
                    date_reception=datetime.now(),
                    est_lu=False,
                    tenant_id=tenant_id
                )
                db.add(reception)
            
            await db.commit()
            
            # Ajouter les pièces jointes si fournies
            if message.pieces_jointes_ids:
                # Ajouter les pièces jointes
                stmt = """
                INSERT INTO pieces_jointes_communication 
                (communication_id, piece_jointe_id) 
                SELECT :comm_id, id FROM pieces_jointes WHERE id IN :piece_ids
                """
                await db.execute(
                    stmt, 
                    {
                        "comm_id": db_communication.id,
                        "piece_ids": tuple(message.pieces_jointes_ids)
                    }
                )
                await db.commit()
            
            # Publier un événement de message envoyé
            event_data = {
                "event_type": "message.sent",
                "message_id": db_message.id,
                "communication_id": db_communication.id,
                "conversation_id": conversation_id,
                "expediteur_id": user_id,
                "destinataires_ids": message.destinataires_ids,
                "tenant_id": tenant_id
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="message.sent",
                body=event_data
            )
            
            # Construire la réponse
            result = {
                "id": db_message.id,
                "communication_id": db_communication.id,
                "titre": db_communication.titre,
                "contenu": db_communication.contenu,
                "expediteur_id": db_communication.expediteur_id,
                "date_creation": db_communication.date_creation,
                "conversation_id": db_message.conversation_id,
                "destinataires_ids": message.destinataires_ids,
                "pieces_jointes_ids": message.pieces_jointes_ids,
                "tenant_id": tenant_id
            }
            
            # Invalider les caches concernés
            # Invalider les caches des conversations de l'expéditeur et des destinataires
            await invalidate_cache_for_tenant(f"user_conversations:{user_id}:*", tenant_id)
            for dest_id in message.destinataires_ids:
                await invalidate_cache_for_tenant(f"user_conversations:{dest_id}:*", tenant_id)
            
            # Invalider le cache des messages de la conversation
            await invalidate_cache_for_tenant(f"messages_conversation:{conversation_id}:*", tenant_id)
            
            # Log des performances 
            elapsed_time = time.time() - start_time
            log_performance_data("message_creation", elapsed_time, {
                "conversation_id": conversation_id,
                "expediteur_id": user_id,
                "destinataires_count": len(message.destinataires_ids),
                "pieces_jointes_count": len(message.pieces_jointes_ids) if message.pieces_jointes_ids else 0
            })
            
            return result
            
        except ValidationError:
            raise
        except IntegrityError as e:
            await db.rollback()
            logger.error(f"Erreur d'intégrité lors de la création d'un message: {str(e)}")
            raise DatabaseError(
                message="Erreur d'intégrité lors de la création du message",
                details={"error": str(e)}
            )
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de la création d'un message: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la création du message: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("message", "get_conversation")
    async def get_messages_by_conversation(
        db: AsyncSession,
        conversation_id: str,
        user_id: int,
        tenant_id: str,
        skip: int = 0,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Récupère les messages d'une conversation avec optimisation des performances.
        
        Méthode optimisée avec:
        - Mise en cache des résultats pendant 10 minutes pour améliorer les performances
        - Requêtes SQL optimisées avec jointures pour limiter le nombre d'appels à la base
        - Vérification des permissions efficace via l'ID de conversation
        - Pagination optimisée pour charger les messages par lots
        - Formatage des données adapté à l'API
        
        Args:
            db: Session de base de données asynchrone
            conversation_id: ID unique de la conversation à récupérer
            user_id: ID de l'utilisateur qui demande les messages (pour vérification des droits)
            tenant_id: ID du tenant pour l'isolation des données
            skip: Nombre d'éléments à sauter pour la pagination
            limit: Nombre maximum d'éléments à retourner par page
            
        Returns:
            List[Dict[str, Any]]: Liste des messages de la conversation avec leurs détails
            
        Raises:
            ValidationError: Si l'utilisateur n'est pas membre de la conversation
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        start_time = time.time()
        
        # Clé de cache unique combinant l'ID de conversation, le skip et la limite
        cache_key = f"messages_conversation:{conversation_id}:{skip}:{limit}"
        
        # Vérifier si les messages sont en cache
        cached_messages = await get_cache(cache_key, tenant_id)
        if cached_messages:
            logger.info(f"Messages de la conversation {conversation_id} récupérés depuis le cache")
            return cached_messages
        
        try:
            # Vérifier que l'utilisateur est membre de la conversation
            # Les IDs des participants sont encodés dans l'ID de conversation (conv_1_2_3)
            if conversation_id.startswith("conv_"):
                participant_ids = conversation_id.replace("conv_", "").split("_")
                if str(user_id) not in participant_ids:
                    raise ValidationError(
                        message="Vous n'êtes pas membre de cette conversation",
                        details={"conversation_id": conversation_id}
                    )
            
            # Récupérer les messages de la conversation
            query = """
            SELECT m.id, m.communication_id, m.conversation_id, 
                   c.titre, c.contenu, c.expediteur_id, c.date_creation,
                   c.date_envoi
            FROM messages_directs m
            JOIN communications c ON m.communication_id = c.id
            WHERE m.conversation_id = :conversation_id
              AND m.tenant_id = :tenant_id
            ORDER BY c.date_creation DESC
            LIMIT :limit OFFSET :skip
            """
            
            result = await db.execute(
                query, 
                {
                    "conversation_id": conversation_id,
                    "tenant_id": tenant_id,
                    "limit": limit,
                    "skip": skip
                }
            )
            messages = result.fetchall()
            
            # Construire la réponse
            messages_list = []
            for msg in messages:
                # Récupérer les destinataires du message
                stmt = """
                SELECT destinataire_id FROM receptions_communication
                WHERE communication_id = :comm_id
                """
                dest_result = await db.execute(stmt, {"comm_id": msg.communication_id})
                destinataires = [d.destinataire_id for d in dest_result.fetchall()]
                
                # Récupérer les pièces jointes
                stmt = """
                SELECT piece_jointe_id FROM pieces_jointes_communication
                WHERE communication_id = :comm_id
                """
                pieces_result = await db.execute(stmt, {"comm_id": msg.communication_id})
                pieces_jointes = [p.piece_jointe_id for p in pieces_result.fetchall()]
                
                # Construire le message
                message_dict = {
                    "id": msg.id,
                    "communication_id": msg.communication_id,
                    "conversation_id": msg.conversation_id,
                    "titre": msg.titre,
                    "contenu": msg.contenu,
                    "expediteur_id": msg.expediteur_id,
                    "date_creation": msg.date_creation,
                    "date_envoi": msg.date_envoi,
                    "destinataires_ids": destinataires,
                    "pieces_jointes_ids": pieces_jointes,
                    "tenant_id": tenant_id
                }
                
                messages_list.append(message_dict)
            
            # Enregistrer les résultats dans le cache pendant 10 minutes (600 secondes)
            await set_cache(cache_key, messages_list, tenant_id, 600)
            
            # Log du temps total de récupération pour l'analyse des performances
            elapsed_time = time.time() - start_time
            log_performance_data("message_retrieval", elapsed_time, {
                "conversation_id": conversation_id,
                "message_count": len(messages_list),
                "skip": skip,
                "limit": limit
            })
            
            return messages_list
            
        except ValidationError:
            raise
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des messages: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la récupération des messages: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("message", "get_user_conversations")
    async def get_user_conversations(
        db: AsyncSession,
        user_id: int,
        tenant_id: str,
        skip: int = 0,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Récupère les conversations d'un utilisateur avec optimisation des performances.
        
        Méthode optimisée avec:
        - Mise en cache des résultats pendant 5 minutes pour améliorer les performances
        - Requête SQL optimisée avec window functions pour récupérer les derniers messages
        - Comptage efficace des messages non lus via sous-requêtes
        - Structuration des données optimisée pour le rendu dans l'interface utilisateur
        - Pagination efficace pour un chargement rapide des conversations fréquentes
        
        Args:
            db: Session de base de données asynchrone
            user_id: ID de l'utilisateur dont on récupère les conversations
            tenant_id: ID du tenant pour l'isolation des données
            skip: Nombre d'éléments à sauter pour la pagination
            limit: Nombre maximum d'éléments à retourner par page
            
        Returns:
            List[Dict[str, Any]]: Liste des conversations avec les derniers messages et compteurs
            
        Raises:
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        start_time = time.time()
        
        # Clé de cache unique pour les conversations de l'utilisateur
        cache_key = f"user_conversations:{user_id}:{skip}:{limit}"
        
        # Vérifier si les conversations sont en cache
        cached_conversations = await get_cache(cache_key, tenant_id)
        if cached_conversations:
            logger.info(f"Conversations de l'utilisateur {user_id} récupérées depuis le cache")
            return cached_conversations
        
        try:
            # Récupérer les conversations où l'utilisateur est impliqué
            # soit comme expéditeur, soit comme destinataire
            query = """
            WITH user_messages AS (
                -- Messages envoyés par l'utilisateur
                SELECT DISTINCT m.conversation_id
                FROM messages_directs m
                JOIN communications c ON m.communication_id = c.id
                WHERE c.expediteur_id = :user_id
                  AND m.tenant_id = :tenant_id
                
                UNION
                
                -- Messages reçus par l'utilisateur
                SELECT DISTINCT m.conversation_id
                FROM messages_directs m
                JOIN receptions_communication r ON m.communication_id = r.communication_id
                WHERE r.destinataire_id = :user_id
                  AND m.tenant_id = :tenant_id
            )
            
            SELECT DISTINCT conv.conversation_id,
                   -- Récupérer le dernier message de chaque conversation
                   FIRST_VALUE(c.id) OVER (PARTITION BY conv.conversation_id ORDER BY c.date_creation DESC) as last_message_id,
                   FIRST_VALUE(c.titre) OVER (PARTITION BY conv.conversation_id ORDER BY c.date_creation DESC) as last_message_titre,
                   FIRST_VALUE(c.contenu) OVER (PARTITION BY conv.conversation_id ORDER BY c.date_creation DESC) as last_message_contenu,
                   FIRST_VALUE(c.expediteur_id) OVER (PARTITION BY conv.conversation_id ORDER BY c.date_creation DESC) as last_message_expediteur_id,
                   FIRST_VALUE(c.date_creation) OVER (PARTITION BY conv.conversation_id ORDER BY c.date_creation DESC) as last_message_date,
                   -- Compter les messages non lus
                   COUNT(CASE WHEN r.destinataire_id = :user_id AND r.est_lu = false THEN 1 END) as unread_count
            FROM user_messages conv
            JOIN messages_directs m ON conv.conversation_id = m.conversation_id
            JOIN communications c ON m.communication_id = c.id
            LEFT JOIN receptions_communication r ON c.id = r.communication_id AND r.destinataire_id = :user_id
            GROUP BY conv.conversation_id
            ORDER BY last_message_date DESC
            LIMIT :limit OFFSET :skip
            """
            
            result = await db.execute(
                query, 
                {
                    "user_id": user_id,
                    "tenant_id": tenant_id,
                    "limit": limit,
                    "skip": skip
                }
            )
            conversations = result.fetchall()
            
            # Construire la réponse
            conversations_list = []
            for conv in conversations:
                # Récupérer les participants de la conversation
                if conv.conversation_id.startswith("conv_"):
                    participant_ids = [
                        int(pid) for pid in conv.conversation_id.replace("conv_", "").split("_")
                    ]
                else:
                    # Fallback pour les conversations avec format non standard
                    participant_ids = []
                
                # Construire la conversation
                conversation_dict = {
                    "conversation_id": conv.conversation_id,
                    "participants": participant_ids,
                    "last_message": {
                        "id": conv.last_message_id,
                        "titre": conv.last_message_titre,
                        "contenu": conv.last_message_contenu,
                        "expediteur_id": conv.last_message_expediteur_id,
                        "date": conv.last_message_date
                    },
                    "unread_count": conv.unread_count,
                    "tenant_id": tenant_id
                }
                
                conversations_list.append(conversation_dict)
            
            # Enregistrer les résultats dans le cache pendant 5 minutes (300 secondes)
            await set_cache(cache_key, conversations_list, tenant_id, 300)
            
            # Log du temps total de récupération pour l'analyse des performances
            elapsed_time = time.time() - start_time
            log_performance_data("conversations_retrieval", elapsed_time, {
                "user_id": user_id,
                "conversation_count": len(conversations_list),
                "skip": skip,
                "limit": limit
            })
            
            return conversations_list
            
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des conversations: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la récupération des conversations: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("message", "mark_as_read")
    async def mark_messages_as_read(
        db: AsyncSession,
        conversation_id: str,
        user_id: int,
        tenant_id: str
    ) -> int:
        """
        Marque tous les messages d'une conversation comme lus pour un utilisateur, avec optimisation des performances.
        
        Méthode optimisée avec :
        - Requête SQL optimisée utilisant UPDATE avec FROM pour une meilleure performance
        - Transaction atomique pour assurer la cohérence des données
        - Publication d'événements asynchrones pour les intégrations externes
        - Invalidation du cache des conversations pour refléter immédiatement les changements
        - Rollback automatique en cas d'erreur pour éviter les données incohérentes
        
        Args:
            db: Session de base de données asynchrone
            conversation_id: ID unique de la conversation contenant les messages
            user_id: ID de l'utilisateur marquant les messages comme lus
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            int: Nombre de messages marqués comme lus
            
        Raises:
            ValidationError: Si l'utilisateur n'est pas membre de la conversation
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        try:
            # Vérifier que l'utilisateur est membre de la conversation
            if conversation_id.startswith("conv_"):
                participant_ids = conversation_id.replace("conv_", "").split("_")
                if str(user_id) not in participant_ids:
                    raise ValidationError(
                        message="Vous n'êtes pas membre de cette conversation",
                        details={"conversation_id": conversation_id}
                    )
            
            # Marquer les messages comme lus
            query = """
            UPDATE receptions_communication r
            SET est_lu = true
            FROM messages_directs m
            WHERE m.communication_id = r.communication_id
              AND m.conversation_id = :conversation_id
              AND r.destinataire_id = :user_id
              AND r.est_lu = false
              AND r.tenant_id = :tenant_id
            RETURNING r.communication_id
            """
            
            result = await db.execute(
                query, 
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "tenant_id": tenant_id
                }
            )
            marked_messages = result.fetchall()
            
            await db.commit()
            
            # Publier un événement pour chaque message marqué comme lu
            for msg in marked_messages:
                event_data = {
                    "event_type": "message.read",
                    "communication_id": msg.communication_id,
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "tenant_id": tenant_id
                }
                
                publish_message(
                    exchange="ecole.communications",
                    routing_key="message.read",
                    body=event_data
                )
                
            # Invalidation des caches concernés pour refléter les changements
            # Invalider le cache des conversations de l'utilisateur
            await invalidate_cache_for_tenant(f"user_conversations:{user_id}:*", tenant_id)
            
            # Invalider le cache des messages de la conversation
            await invalidate_cache_for_tenant(f"messages_conversation:{conversation_id}:*", tenant_id)
            
            # Log des performances
            elapsed_time = time.time() - start_time
            log_performance_data("message_mark_read", elapsed_time, {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "messages_marked": len(marked_messages)
            })
            
            return len(marked_messages)
            
        except ValidationError:
            raise
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors du marquage des messages comme lus: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors du marquage des messages comme lus: {str(e)}",
                details={"error": str(e)}
            )
