"""
Fonctions utilitaires pour initialiser et fermer les connexions 
aux services externes
"""
from app.utils.cache import init_redis_pool, close_redis_pool
from app.utils.messaging import RabbitMQConnection

async def setup_redis():
    """
    Initialise la connexion à Redis
    """
    return await init_redis_pool()



async def close_redis():
    """
    Ferme la connexion à Redis
    """
    await close_redis_pool()



async def setup_rabbitmq():
    """
    Initialise la connexion à RabbitMQ
    """
    return await RabbitMQConnection.initialize()



async def close_rabbitmq():
    """
    Ferme la connexion à RabbitMQ
    """
    await RabbitMQConnection.close()
