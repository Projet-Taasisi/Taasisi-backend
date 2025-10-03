"""
Utilitaires pour la messagerie avec RabbitMQ
Gestion des communications asynchrones pour les notifications et les tâches
"""
import os
import json
import logging
import aio_pika
from aio_pika import ExchangeType
from typing import Dict, Any, List, Callable, Optional
from functools import wraps
from datetime import datetime
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration RabbitMQ
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
RABBITMQ_ENABLED = os.getenv("RABBITMQ_ENABLED", "true").lower() == "true"
EXCHANGE_NAME = os.getenv("RABBITMQ_EXCHANGE", "ecole_exchange")

# Configuration du logger
logger = logging.getLogger("evaluation-service.messaging")

class RabbitMQConnection:
    """
    Gestionnaire de connexion RabbitMQ
    """
    _connection = None
    _channel = None
    _exchange = None
    _initialized = False
    
    @classmethod
    async def initialize(cls) -> bool:
        """
        Initialise la connexion à RabbitMQ
        
        Returns:
            bool: True si l'initialisation a réussi, False sinon
        """
        if not RABBITMQ_ENABLED:
            logger.info("RabbitMQ est désactivé dans la configuration")
            return False
        
        if cls._initialized:
            return True
        
        try:
            # Établir la connexion
            cls._connection = await aio_pika.connect_robust(RABBITMQ_URL)
            
            # Créer un canal
            cls._channel = await cls._connection.channel()
            
            # Déclarer l'échange topic
            cls._exchange = await cls._channel.declare_exchange(
                EXCHANGE_NAME,
                ExchangeType.TOPIC,
                durable=True
            )
            
            cls._initialized = True
            logger.info("Connexion RabbitMQ initialisée avec succès")
            return True
        except Exception as e:
            logger.error(f"Erreur lors de l'initialisation de RabbitMQ: {str(e)}")
            return False
    
    @classmethod
    async def close(cls) -> None:
        """
        Ferme la connexion à RabbitMQ
        """
        if cls._connection and not cls._connection.is_closed:
            await cls._connection.close()
            cls._initialized = False
            logger.info("Connexion RabbitMQ fermée")
    
    @classmethod
    async def get_exchange(cls) -> Optional[aio_pika.Exchange]:
        """
        Récupère l'échange RabbitMQ
        
        Returns:
            Exchange: L'échange RabbitMQ ou None si non initialisé
        """
        if not cls._initialized:
            await cls.initialize()
        
        return cls._exchange
    
    @classmethod
    async def get_channel(cls) -> Optional[aio_pika.Channel]:
        """
        Récupère le canal RabbitMQ
        
        Returns:
            Channel: Le canal RabbitMQ ou None si non initialisé
        """
        if not cls._initialized:
            await cls.initialize()
        
        return cls._channel
    
    @classmethod
    def is_connected(cls) -> bool:
        """
        Vérifie si RabbitMQ est connecté
        
        Returns:
            bool: True si connecté, False sinon
        """
        if not RABBITMQ_ENABLED:
            return False
        
        return cls._initialized and cls._connection and not cls._connection.is_closed

async def publish_message(routing_key: str, message_data: Dict[str, Any], tenant_id: str) -> bool:
    """
    Publie un message dans RabbitMQ
    
    Args:
        routing_key: Clé de routage pour le message
        message_data: Données du message à envoyer
        tenant_id: ID du tenant
    
    Returns:
        bool: True si le message a été publié, False sinon
    """
    if not RABBITMQ_ENABLED:
        logger.info(f"RabbitMQ désactivé, message non envoyé: {routing_key}")
        return False
    
    exchange = await RabbitMQConnection.get_exchange()
    if exchange is None:
        logger.error("Impossible de publier le message: échange RabbitMQ non initialisé")
        return False
    
    try:
        # Ajouter des métadonnées au message
        message = {
            "data": message_data,
            "metadata": {
                "tenant_id": tenant_id,
                "service": "evaluation",
                "timestamp": datetime.now().isoformat(),
                "routing_key": routing_key
            }
        }
        
        # Publier le message
        await exchange.publish(
            aio_pika.Message(
                body=json.dumps(message).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                content_type="application/json"
            ),
            routing_key=routing_key
        )
        
        logger.info(f"Message publié avec succès: {routing_key}")
        return True
    except Exception as e:
        logger.error(f"Erreur lors de la publication du message: {str(e)}")
        return False

async def setup_consumer(queue_name: str, binding_keys: List[str], callback: Callable) -> Optional[aio_pika.Queue]:
    """
    Configure un consommateur RabbitMQ
    
    Args:
        queue_name: Nom de la file d'attente
        binding_keys: Liste des clés de liaison pour le routage
        callback: Fonction à appeler lors de la réception d'un message
    
    Returns:
        Queue: La file d'attente créée ou None en cas d'erreur
    """
    if not RABBITMQ_ENABLED:
        logger.info(f"RabbitMQ désactivé, consommateur non configuré: {queue_name}")
        return None
    
    channel = await RabbitMQConnection.get_channel()
    exchange = await RabbitMQConnection.get_exchange()
    
    if channel is None or exchange is None:
        logger.error("Impossible de configurer le consommateur: RabbitMQ non initialisé")
        return None
    
    try:
        # Déclarer la file d'attente
        queue = await channel.declare_queue(
            f"evaluation.{queue_name}",
            durable=True,
            auto_delete=False
        )
        
        # Lier la file d'attente à l'échange avec les clés de liaison
        for binding_key in binding_keys:
            await queue.bind(exchange, routing_key=binding_key)
        
        # Configurer le consommateur
        await queue.consume(callback)
        
        logger.info(f"Consommateur configuré avec succès: {queue_name}")
        return queue
    except Exception as e:
        logger.error(f"Erreur lors de la configuration du consommateur: {str(e)}")
        return None

async def process_message(message: aio_pika.IncomingMessage) -> None:
    """
    Traite un message entrant de RabbitMQ
    
    Args:
        message: Message entrant à traiter
    """
    async with message.process():
        try:
            # Décodage du message
            body = message.body.decode()
            data = json.loads(body)
            
            # Extraction des données et métadonnées
            payload = data.get("data", {})
            metadata = data.get("metadata", {})
            routing_key = metadata.get("routing_key")
            tenant_id = metadata.get("tenant_id")
            
            logger.info(f"Message reçu: {routing_key} - Tenant: {tenant_id}")
            
            # Traiter le message selon sa clé de routage
            if routing_key == "evaluation.generate_bulletin":
                # Logique pour générer un bulletin
                logger.info(f"Génération de bulletin demandée - Elève: {payload.get('eleve_id')}")
                # TODO: Implémenter la logique de génération de bulletin
            
            elif routing_key == "evaluation.calculate_ranks":
                # Logique pour calculer les rangs dans une classe
                logger.info(f"Calcul des rangs demandé - Classe: {payload.get('classe_id')}")
                # TODO: Implémenter la logique de calcul des rangs
            
            elif routing_key == "evaluation.notify_results":
                # Logique pour envoyer des notifications de résultats
                logger.info(f"Notification de résultats demandée - Période: {payload.get('periode_id')}")
                # TODO: Implémenter la logique de notification des résultats
            
            else:
                logger.warning(f"Clé de routage non reconnue: {routing_key}")
        
        except json.JSONDecodeError as e:
            logger.error(f"Erreur de décodage JSON: {str(e)}")
        except Exception as e:
            logger.error(f"Erreur lors du traitement du message: {str(e)}")

def publish_task(func):
    """
    Décorateur pour publier une tâche asynchrone via RabbitMQ
    
    Args:
        func: Fonction à décorer
    """
    @wraps(func)
    async def wrapper(*args, **kwargs):
        # Extraire tenant_id des arguments
        tenant_id = None
        for arg in args:
            if hasattr(arg, "tenant_id"):
                tenant_id = arg.tenant_id
                break
        
        if tenant_id is None:
            tenant_id = kwargs.get("tenant_id")
        
        if tenant_id is None:
            logger.error("Impossible de publier la tâche: tenant_id non fourni")
            return await func(*args, **kwargs)
        
        # Construire la clé de routage
        routing_key = f"evaluation.task.{func.__name__}"
        
        # Construire les données du message
        message_data = {
            "function": func.__name__,
            "args": [str(arg) for arg in args if not isinstance(arg, (str, int, float, bool, type(None)))],
            "kwargs": {
                k: v for k, v in kwargs.items()
                if isinstance(v, (str, int, float, bool, type(None)))
            }
        }
        
        # Publier le message
        success = await publish_message(routing_key, message_data, tenant_id)
        
        if success:
            logger.info(f"Tâche publiée avec succès: {func.__name__}")
            return {"status": "enqueued", "task": func.__name__}
        else:
            logger.warning(f"Échec de publication de la tâche, exécution synchrone: {func.__name__}")
            return await func(*args, **kwargs)
    
    return wrapper
