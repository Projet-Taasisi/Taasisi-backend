"""
Gestion des messages RabbitMQ pour le service d'authentification.

Ce module fournit:
- Une interface asynchrone avec RabbitMQ
- Des fonctions utilitaires pour publier des événements
- Support de la publication d'événements tenant-aware
- Gestion robuste des erreurs
"""

import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, Optional

import aio_pika
from aio_pika.abc import AbstractRobustConnection

from app.core.config import settings

logger = logging.getLogger(__name__)

# Variable globale pour la connexion RabbitMQ
rabbitmq_connection: Optional[AbstractRobustConnection] = None
rabbitmq_channel: Optional[aio_pika.abc.AbstractChannel] = None


async def init_rabbitmq():
    """
    Initialise la connexion RabbitMQ.
    Cette fonction est appelée au démarrage de l'application.

    Returns:
        AbstractRobustConnection: Connexion RabbitMQ
    """
    global rabbitmq_connection, rabbitmq_channel
    start_time = time.time()

    try:
        # Utiliser l'URL RabbitMQ depuis la configuration
        rabbitmq_url = settings.RABBITMQ_URL
        logger.info(f"Connecting to RabbitMQ at {rabbitmq_url}")

        # Connexion robuste qui se reconnecte automatiquement
        rabbitmq_connection = await aio_pika.connect_robust(rabbitmq_url, timeout=5.0)

        # Création du canal
        rabbitmq_channel = await rabbitmq_connection.channel()

        # Déclaration de l'exchange
        await rabbitmq_channel.declare_exchange(
            settings.RABBITMQ_EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True
        )

        duration = time.time() - start_time
        logger.info(
            f"RabbitMQ connection established in {duration:.4f}s",
            extra={"duration": duration},
        )
        return rabbitmq_connection
    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"Failed to connect to RabbitMQ: {str(e)}",
            extra={"duration": duration, "error": str(e)},
        )
        raise


async def close_rabbitmq():
    """
    Ferme proprement la connexion RabbitMQ.
    Cette fonction est appelée lors de l'arrêt de l'application.
    """
    global rabbitmq_connection, rabbitmq_channel

    if rabbitmq_channel:
        logger.info("Closing RabbitMQ channel")
        await rabbitmq_channel.close()
        rabbitmq_channel = None

    if rabbitmq_connection:
        logger.info("Closing RabbitMQ connection")
        await rabbitmq_connection.close()
        rabbitmq_connection = None


async def get_rabbitmq_channel() -> Optional[aio_pika.abc.AbstractChannel]:
    """
    Récupère le canal RabbitMQ.

    Returns:
        AbstractChannel: Canal RabbitMQ ou None si non disponible
    """
    global rabbitmq_channel
    if not rabbitmq_channel:
        try:
            await init_rabbitmq()
        except Exception as e:
            logger.warning(f"Failed to initialize RabbitMQ: {e}")
            return None
    return rabbitmq_channel


async def publish_event(
    event_type: str,
    payload: Dict[str, Any],
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    routing_key: Optional[str] = None,
) -> bool:
    """
    Publie un événement dans RabbitMQ.

    Args:
        event_type (str): Type d'événement (ex: "user.created")
        payload (Dict[str, Any]): Données de l'événement
        tenant_id (Optional[str]): Identifiant du tenant
        user_id (Optional[str]): Identifiant de l'utilisateur
        routing_key (Optional[str]): Clé de routage personnalisée

    Returns:
        bool: True si l'événement a été publié avec succès
    """
    start_time = time.time()

    if not routing_key:
        routing_key = event_type

    event_data = {
        "event_type": event_type,
        "timestamp": datetime.utcnow().isoformat(),
        "payload": payload,
    }

    # Ajouter des métadonnées si disponibles
    if tenant_id:
        event_data["tenant_id"] = tenant_id
    if user_id:
        event_data["user_id"] = user_id

    try:
        channel = await get_rabbitmq_channel()
        if channel is None:
            logger.warning(f"RabbitMQ not available, skipping event {event_type}")
            return False
        exchange = await channel.get_exchange(settings.RABBITMQ_EXCHANGE)

        # Publier le message
        await exchange.publish(
            aio_pika.Message(
                body=json.dumps(event_data).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=routing_key,
        )

        duration = time.time() - start_time
        logger.info(
            f"Published event {event_type} in {duration:.4f}s",
            extra={
                "event_type": event_type,
                "tenant_id": tenant_id,
                "user_id": user_id,
                "duration": duration,
            },
        )
        return True
    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"Failed to publish event {event_type}: {str(e)}",
            extra={
                "event_type": event_type,
                "tenant_id": tenant_id,
                "user_id": user_id,
                "duration": duration,
                "error": str(e),
            },
        )
        return False


async def publish_user_event(
    event_subtype: str,
    user_id: str,
    user_data: Dict[str, Any],
    tenant_id: Optional[str] = None,
) -> bool:
    """
    Publie un événement lié à un utilisateur.

    Args:
        event_subtype (str): Sous-type d'événement (ex: "created", "updated")
        user_id (str): Identifiant de l'utilisateur
        user_data (Dict[str, Any]): Données de l'utilisateur
        tenant_id (Optional[str]): Identifiant du tenant

    Returns:
        bool: True si l'événement a été publié avec succès
    """
    event_type = f"user.{event_subtype}"
    payload = {"user_id": user_id, "user_data": user_data}

    # Ajout d'informations tenant si disponibles
    if tenant_id:
        payload["tenant_id"] = tenant_id

    return await publish_event(
        event_type=event_type, payload=payload, tenant_id=tenant_id, user_id=user_id
    )


async def publish_auth_event(
    event_subtype: str,
    user_id: str,
    auth_data: Dict[str, Any],
    tenant_id: Optional[str] = None,
) -> bool:
    """
    Publie un événement lié à l'authentification.

    Args:
        event_subtype (str): Sous-type d'événement (ex: "login", "logout")
        user_id (str): Identifiant de l'utilisateur
        auth_data (Dict[str, Any]): Données d'authentification
        tenant_id (Optional[str]): Identifiant du tenant

    Returns:
        bool: True si l'événement a été publié avec succès
    """
    event_type = f"auth.{event_subtype}"
    payload = {"user_id": user_id, "auth_data": auth_data}

    # Ajout d'informations tenant si disponibles
    if tenant_id:
        payload["tenant_id"] = tenant_id

    return await publish_event(
        event_type=event_type, payload=payload, tenant_id=tenant_id, user_id=user_id
    )
