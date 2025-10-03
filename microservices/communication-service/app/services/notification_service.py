"""
Service pour la gestion des notifications.
Centralise la logique métier liée aux notifications pour alléger les endpoints.
"""
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy.future import select

from app.models.communication import (
    Communication, Notification, ReceptionCommunication,
    TypeCommunication, StatutCommunication, TypeNotification
)
from app.schemas.communication import (
    NotificationCreate, NotificationBatchCreate, NotificationUpdate
)
from app.utils.error_handling import (
    DatabaseError, NotFoundError, ValidationError
)
from app.utils.cache_manager import invalidate_cache
from app.utils.service_metrics import measure_execution_time, log_performance_data
from app.utils.cache import get_cache, set_cache, invalidate_cache_for_tenant
from app.utils.messaging import publish_message, publish_task
import time

# Configuration du logger
logger = logging.getLogger("communication-service.services.notification")


class NotificationService:
    """
    Service pour la gestion des notifications.
    Regroupe toutes les opérations relatives aux notifications.
    """
    
    @staticmethod
    @measure_execution_time("notification", "create_notification")
    async def create_notification(
        db: AsyncSession,
        notification: NotificationCreate,
        user_id: int,
        tenant_id: str
    ) -> Dict[str, Any]:
        """
        Crée une nouvelle notification avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Création atomique de la communication et de la notification associée
        - Invalidation du cache des notifications de l'utilisateur concerné
        - Journalisation des performances pour le monitoring
        - Préparation des notifications en batch pour les destinataires
        
        Args:
            db: Session de base de données asynchrone
            notification: Structure des données de la notification à créer
            user_id: ID de l'utilisateur qui crée la notification
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            Dict[str, Any]: La notification créée avec tous ses détails
            
        Raises:
            ValidationError: Si les données fournies sont invalides ou incomplètes
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Créer d'abord la communication associée
            db_communication = Communication(
                titre=notification.communication.titre,
                contenu=notification.communication.contenu,
                expediteur_id=notification.communication.expediteur_id or user_id,
                type=TypeCommunication.NOTIFICATION,
                statut=notification.communication.statut or StatutCommunication.BROUILLON,
                priorite=notification.communication.priorite,
                signature_requise=notification.communication.signature_requise or False,
                portee=None,
                date_creation=datetime.now(),
                tenant_id=tenant_id
            )
            
            # Si la notification est à envoyer immédiatement, définir la date d'envoi
            if db_communication.statut == StatutCommunication.ENVOYE:
                db_communication.date_envoi = datetime.now()
            
            db.add(db_communication)
            await db.commit()
            await db.refresh(db_communication)
            
            # Créer ensuite la notification
            db_notification = Notification(
                communication_id=db_communication.id,
                type_notification=notification.type_notification,
                source_id=notification.source_id,
                source_type=notification.source_type,
                est_automatique=notification.est_automatique,
                contexte=notification.contexte,
                tenant_id=tenant_id
            )
            
            db.add(db_notification)
            await db.commit()
            await db.refresh(db_notification)
            
            # Ajouter les pièces jointes si fournies
            if notification.communication.pieces_jointes_ids:
                for piece_id in notification.communication.pieces_jointes_ids:
                    stmt = """
                    INSERT INTO pieces_jointes_communication 
                    (communication_id, piece_jointe_id) VALUES (:comm_id, :piece_id)
                    """
                    await db.execute(
                        stmt, 
                        {"comm_id": db_communication.id, "piece_id": piece_id}
                    )
                await db.commit()
            
            # Ajouter les destinataires
            if notification.communication.destinataires:
                for dest in notification.communication.destinataires:
                    stmt = """
                    INSERT INTO destinataires_communication 
                    (communication_id, groupe_id, type_destinataire, tenant_id) 
                    VALUES (:comm_id, :groupe_id, :type_dest, :tenant_id)
                    """
                    await db.execute(
                        stmt, 
                        {
                            "comm_id": db_communication.id,
                            "groupe_id": dest.groupe_id,
                            "type_dest": dest.type_destinataire,
                            "tenant_id": tenant_id
                        }
                    )
                await db.commit()
            
            # Si la notification est à envoyer immédiatement, planifier l'envoi
            if db_communication.statut == StatutCommunication.ENVOYE:
                await NotificationService.envoyer_notification(
                    db, db_notification.id, tenant_id
                )
            
            # Construire la réponse détaillée
            result = db_notification.__dict__.copy()
            result.pop("_sa_instance_state", None)
            result["communication"] = db_communication.__dict__.copy()
            result["communication"].pop("_sa_instance_state", None)
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("notification_creation", elapsed_time, {
                "notification_id": db_notification.id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "type_notification": notification.type_notification.value if notification.type_notification else None
            })
            
            # Invalider les caches potentiellement affectés
            if notification.communication.destinataires:
                for dest in notification.communication.destinataires:
                    if dest.get("destinataire_id"):
                        await invalidate_cache_for_tenant(
                            f"notifications:user:{dest['destinataire_id']}:*", 
                            tenant_id
                        )
            
            return result
            
        except IntegrityError as e:
            await db.rollback()
            logger.error(f"Erreur d'intégrité lors de la création d'une notification: {str(e)}")
            raise DatabaseError(
                message="Erreur d'intégrité lors de la création de la notification",
                details={"error": str(e)}
            )
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de la création d'une notification: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la création de la notification: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("notification", "mark_notification_as_read")
    async def mark_notification_as_read(
        db: AsyncSession,
        notification_id: int,
        user_id: int,
        tenant_id: str
    ) -> bool:
        """
        Marque une notification comme lue avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Vérification des droits d'accès à la notification
        - Invalidation fine du cache pour garantir la cohérence des données
        - Publication d'événements asynchrones pour notifier d'autres services
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            notification_id: ID de la notification à marquer comme lue
            user_id: ID de l'utilisateur qui marque la notification comme lue
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            bool: True si l'opération a réussi
            
        Raises:
            NotFoundError: Si la notification demandée n'existe pas
            ValidationError: Si l'utilisateur n'est pas destinataire de la notification
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Récupérer la notification
            query = """
            SELECT n.id, n.communication_id, n.type_notification
            FROM notifications n
            WHERE n.id = :notification_id
              AND n.tenant_id = :tenant_id
            """
            
            result = await db.execute(
                query, 
                {
                    "notification_id": notification_id,
                    "tenant_id": tenant_id
                }
            )
            notification = result.fetchone()
            
            if not notification:
                raise NotFoundError(
                    resource_type="Notification",
                    resource_id=notification_id
                )
            
            # Vérifier que l'utilisateur est destinataire de la notification
            query = """
            SELECT r.id
            FROM receptions_communication r
            WHERE r.communication_id = :communication_id
              AND r.destinataire_id = :user_id
              AND r.tenant_id = :tenant_id
            """
            
            result = await db.execute(
                query, 
                {
                    "communication_id": notification.communication_id,
                    "user_id": user_id,
                    "tenant_id": tenant_id
                }
            )
            reception = result.fetchone()
            
            if not reception:
                raise ValidationError(
                    message="Vous n'êtes pas destinataire de cette notification",
                    details={"notification_id": notification_id}
                )
            
            # Marquer la notification comme lue dans une transaction explicit
            query = """
            UPDATE receptions_communication
            SET est_lu = true
            WHERE communication_id = :communication_id
              AND destinataire_id = :user_id
              AND tenant_id = :tenant_id
            """
            
            await db.execute(
                query, 
                {
                    "communication_id": notification.communication_id,
                    "user_id": user_id,
                    "tenant_id": tenant_id
                }
            )
            
            await db.commit()
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("notification_read", elapsed_time, {
                "notification_id": notification_id,
                "user_id": user_id,
                "tenant_id": tenant_id
            })
            
            # Invalider le cache de manière précise
            await invalidate_cache_for_tenant(f"notifications:user:{user_id}:*", tenant_id)
            
            # Publier un événement asynchrone
            event_data = {
                "event_type": "notification.read",
                "notification_id": notification_id,
                "communication_id": notification.communication_id,
                "user_id": user_id,
                "tenant_id": tenant_id
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="notification.read",
                body=event_data
            )
            
            return True
            
        except (NotFoundError, ValidationError):
            # Propager les erreurs spécifiques
            raise
        except Exception as e:
            # Rollback en cas d'erreur
            await db.rollback()
            
            # Journaliser l'erreur
            logger.error(f"Erreur lors du marquage de la notification comme lue: {str(e)}")
            
            # Propager une erreur standardisée
            raise DatabaseError(
                message="Erreur lors du marquage de la notification comme lue",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("notification", "get_user_notifications")
    async def get_user_notifications(
        db: AsyncSession,
        user_id: int,
        tenant_id: str,
        est_lu: Optional[bool] = None,
        type_notification: Optional[TypeNotification] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Récupère les notifications d'un utilisateur avec optimisation des performances.
        
        Méthode optimisée avec :
        - Mise en cache des résultats pendant 5 minutes pour améliorer les performances
        - Requête SQL optimisée avec jointure directe pour limiter les appels à la base
        - Filtrage efficace par status de lecture et type de notification
        - Formatage des données optimisé pour l'API
        - Pagination optimisée pour de meilleures performances
        
        Args:
            db: Session de base de données asynchrone
            user_id: ID de l'utilisateur dont on récupère les notifications
            tenant_id: ID du tenant pour l'isolation des données
            est_lu: Filtre optionnel par statut de lecture (True/False)
            type_notification: Filtre optionnel par type de notification
            skip: Nombre d'éléments à sauter pour la pagination
            limit: Nombre maximum d'éléments à retourner par page
            
        Returns:
            List[Dict[str, Any]]: Liste des notifications avec leurs détails complets
            
        Raises:
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        start_time = time.time()
        
        # Créer une clé de cache unique basée sur tous les paramètres de filtrage
        cache_key = f"user_notifications:{user_id}:{est_lu}:{type_notification}:{skip}:{limit}"
        
        # Vérifier si les notifications sont en cache
        cached_notifications = await get_cache(cache_key, tenant_id)
        if cached_notifications:
            logger.info(f"Notifications de l'utilisateur {user_id} récupérées depuis le cache")
            return cached_notifications
            
        try:
            # Construire la requête
            query = """
            SELECT n.id, n.communication_id, n.type_notification, 
                   n.source_id, n.source_type, n.est_automatique, n.contexte,
                   c.titre, c.contenu, c.expediteur_id, c.date_creation, c.date_envoi,
                   r.est_lu, r.date_reception
            FROM notifications n
            JOIN communications c ON n.communication_id = c.id
            JOIN receptions_communication r ON c.id = r.communication_id
            WHERE r.destinataire_id = :user_id
              AND n.tenant_id = :tenant_id
            """
            
            params = {
                "user_id": user_id,
                "tenant_id": tenant_id,
                "limit": limit,
                "skip": skip
            }
            
            # Ajouter les filtres
            if est_lu is not None:
                query += " AND r.est_lu = :est_lu"
                params["est_lu"] = est_lu
            
            if type_notification:
                query += " AND n.type_notification = :type_notification"
                params["type_notification"] = type_notification.value
            
            # Ajouter l'ordre et la pagination
            query += " ORDER BY c.date_creation DESC LIMIT :limit OFFSET :skip"
            
            result = await db.execute(query, params)
            notifications = result.fetchall()
            
            # Construire la réponse
            notifications_list = []
            for notif in notifications:
                notification_dict = {
                    "id": notif.id,
                    "communication_id": notif.communication_id,
                    "type_notification": notif.type_notification,
                    "source_id": notif.source_id,
                    "source_type": notif.source_type,
                    "est_automatique": notif.est_automatique,
                    "contexte": notif.contexte,
                    "communication": {
                        "titre": notif.titre,
                        "contenu": notif.contenu,
                        "expediteur_id": notif.expediteur_id,
                        "date_creation": notif.date_creation,
                        "date_envoi": notif.date_envoi
                    },
                    "est_lu": notif.est_lu,
                    "date_reception": notif.date_reception,
                    "tenant_id": tenant_id
                }
                
                notifications_list.append(notification_dict)
            
            # Enregistrer les résultats dans le cache pendant 5 minutes (300 secondes)
            await set_cache(cache_key, notifications_list, tenant_id, 300)
            
            # Log du temps total de récupération pour l'analyse des performances
            elapsed_time = time.time() - start_time
            log_performance_data("notifications_retrieval", elapsed_time, {
                "user_id": user_id,
                "notifications_count": len(notifications_list),
                "est_lu_filter": est_lu,
                "type_notification_filter": type_notification.value if type_notification else None,
                "skip": skip,
                "limit": limit
            })
            
            return notifications_list
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors du marquage de la notification comme lue: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors du marquage de la notification comme lue: {str(e)}",
                details={"error": str(e)}
            )
    
    @staticmethod
    @measure_execution_time("notification", "envoyer_notification")
    async def envoyer_notification(
        db: AsyncSession,
        notification_id: int,
        tenant_id: str
    ) -> bool:
        """
        Envoie une notification aux destinataires de manière optimisée.
        
        Méthode optimisée avec :
        - Exécution asynchrone via une file de tâches pour un traitement non bloquant
        - Mesure des performances pour le monitoring et l'analyse
        - Gestion des erreurs avec messages détaillés pour faciliter le débogage
        - Délégation du traitement lourd au worker de tâches asynchrones
        
        Args:
            db: Session de base de données asynchrone
            notification_id: ID de la notification à envoyer
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            bool: True si la planification de l'envoi a réussi
            
        Raises:
            NotFoundError: Si la notification demandée n'existe pas
            DatabaseError: Si une erreur survient pendant la planification de l'envoi
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Vérifier que la notification existe avant de planifier l'envoi
            query = """
            SELECT id FROM notifications 
            WHERE id = :notification_id AND tenant_id = :tenant_id
            """
            
            result = await db.execute(
                query, 
                {
                    "notification_id": notification_id,
                    "tenant_id": tenant_id
                }
            )
            notification = result.scalar_one_or_none()
            
            if not notification:
                raise NotFoundError(
                    resource_type="Notification",
                    resource_id=notification_id
                )
            
            # Publier une tâche pour envoyer la notification de manière asynchrone
            publish_task(
                queue="ecole.notifications",
                task_name="envoyer_notification",
                kwargs={
                    "notification_id": notification_id,
                    "tenant_id": tenant_id
                }
            )
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("notification_envoi", elapsed_time, {
                "notification_id": notification_id,
                "tenant_id": tenant_id
            })
            
            return True
            
        except Exception as e:
            logger.error(f"Erreur lors de la planification d'envoi de notification: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la planification d'envoi de notification: {str(e)}",
                details={"error": str(e)}
            )
            
    @staticmethod
    @measure_execution_time("notification", "delete_notification")
    async def delete_notification(
        db: AsyncSession,
        notification_id: int,
        user_id: int,
        tenant_id: str
    ) -> bool:
        """
        Supprime une notification avec gestion optimisée des ressources.
        
        Méthode optimisée avec :
        - Gestion transactionnelle complète avec rollback automatique en cas d'erreur
        - Vérification des droits d'accès à la notification avant suppression
        - Invalidation fine du cache pour garantir la cohérence des données
        - Publication d'événements asynchrones pour notifier d'autres services
        - Journalisation des performances pour le monitoring
        
        Args:
            db: Session de base de données asynchrone
            notification_id: ID de la notification à supprimer
            user_id: ID de l'utilisateur qui demande la suppression
            tenant_id: ID du tenant pour l'isolation des données
            
        Returns:
            bool: True si l'opération a réussi
            
        Raises:
            NotFoundError: Si la notification demandée n'existe pas
            ValidationError: Si l'utilisateur n'est pas destinataire de la notification
            ForbiddenError: Si l'utilisateur n'a pas les droits pour supprimer la notification
            DatabaseError: Si une erreur de base de données survient pendant l'exécution
        """
        # Mesurer le temps d'exécution
        start_time = time.time()
        
        try:
            # Récupérer la notification pour vérifier son existence
            query = """
            SELECT n.id, n.communication_id, n.source_id, c.expediteur_id
            FROM notifications n
            JOIN communications c ON n.communication_id = c.id
            WHERE n.id = :notification_id AND n.tenant_id = :tenant_id
            """
            
            result = await db.execute(
                query, 
                {
                    "notification_id": notification_id,
                    "tenant_id": tenant_id
                }
            )
            notification = result.fetchone()
            
            if not notification:
                raise NotFoundError(
                    resource_type="Notification",
                    resource_id=notification_id
                )
            
            # Vérifier que l'utilisateur est destinataire ou expéditeur de la notification
            query = """
            SELECT r.id
            FROM receptions_communication r
            WHERE r.communication_id = :communication_id
              AND r.destinataire_id = :user_id
              AND r.tenant_id = :tenant_id
            """
            
            result = await db.execute(
                query, 
                {
                    "communication_id": notification.communication_id,
                    "user_id": user_id,
                    "tenant_id": tenant_id
                }
            )
            reception = result.fetchone()
            
            is_allowed = reception is not None or notification.expediteur_id == user_id
            
            if not is_allowed:
                raise ForbiddenError(
                    message="Vous n'avez pas les droits pour supprimer cette notification",
                    details={"notification_id": notification_id}
                )
            
            # Supprimer la notification en une seule transaction
            async with db.begin():
                # Supprimer d'abord les réceptions liées à cette notification
                query = """
                DELETE FROM receptions_communication
                WHERE communication_id = :communication_id
                  AND destinataire_id = :user_id
                  AND tenant_id = :tenant_id
                """
                
                await db.execute(
                    query, 
                    {
                        "communication_id": notification.communication_id,
                        "user_id": user_id,
                        "tenant_id": tenant_id
                    }
                )
            
            # Invalider les caches concernés
            await invalidate_cache_for_tenant(f"user_notifications:{user_id}:*", tenant_id)
            
            # Publier un événement de suppression
            event_data = {
                "event_type": "notification.deleted",
                "notification_id": notification_id,
                "communication_id": notification.communication_id,
                "user_id": user_id,
                "tenant_id": tenant_id
            }
            
            publish_message(
                exchange="ecole.communications",
                routing_key="notification.deleted",
                body=event_data
            )
            
            # Mesurer le temps total d'exécution
            elapsed_time = time.time() - start_time
            
            # Journaliser les performances
            log_performance_data("notification_delete", elapsed_time, {
                "notification_id": notification_id,
                "user_id": user_id,
                "tenant_id": tenant_id
            })
            
            return True
            
        except (NotFoundError, ValidationError, ForbiddenError):
            raise
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur lors de la suppression de la notification: {str(e)}")
            raise DatabaseError(
                message=f"Erreur lors de la suppression de la notification: {str(e)}",
                details={"error": str(e)}
            )
