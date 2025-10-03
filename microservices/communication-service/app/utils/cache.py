"""
Utilitaires pour le cache Redis avec support multi-tenant
"""
import os
import json
import logging
import redis.asyncio as redis
from functools import wraps
from typing import Optional, Callable, Any
import inspect
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration Redis
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/2")
REDIS_ENABLED = os.getenv("REDIS_ENABLED", "true").lower() == "true"

# Utiliser un logging approprié comme dans le reste du service
logger = logging.getLogger("communication-service.cache")

# Pool de connexions Redis global
redis_pool = None

async def init_redis_pool() -> redis.Redis:
    """
    Initialise le pool de connexions Redis
    """
    global redis_pool
    if not REDIS_ENABLED:
        return None
    
    if redis_pool is None:
        redis_pool = redis.from_url(REDIS_URL, decode_responses=True)
        try:
            # Tester la connexion
            await redis_pool.ping()
        except redis.ConnectionError:
            # En cas d'erreur, désactiver Redis
            redis_pool = None
    
    return redis_pool

async def close_redis_pool() -> None:
    """
    Ferme le pool de connexions Redis
    """
    global redis_pool
    if redis_pool is not None:
        await redis_pool.close()
        redis_pool = None

async def get_redis() -> Optional[redis.Redis]:
    """
    Renvoie une connexion Redis valide ou None si Redis est désactivé
    """
    if not REDIS_ENABLED:
        return None
    
    if redis_pool is None:
        await init_redis_pool()
    
    return redis_pool

def tenant_aware_cache(*, expire: int = 60, key_builder: Optional[Callable] = None):
    """
    Décorateur pour mettre en cache les résultats des fonctions en tenant compte du tenant_id
    
    Args:
        expire: Durée d'expiration du cache en secondes
        key_builder: Fonction optionnelle pour construire la clé de cache
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Récupérer tenant_id des arguments
            tenant_id = None
            for arg in args:
                if hasattr(arg, "tenant_id"):
                    tenant_id = arg.tenant_id
                    break
            
            if tenant_id is None:
                tenant_id = kwargs.get("tenant_id")
            
            if tenant_id is None:
                # Si aucun tenant_id n'est trouvé, exécuter la fonction sans cache
                return await func(*args, **kwargs)
            
            # Construire la clé de cache
            if key_builder:
                cache_key = key_builder(*args, **kwargs)
            else:
                # Extraire les arguments et les valeurs des paramètres
                sig = inspect.signature(func)
                bound_args = sig.bind(*args, **kwargs)
                bound_args.apply_defaults()
                
                # Construire une représentation de chaîne des arguments
                arg_str = json.dumps({
                    k: str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v
                    for k, v in bound_args.arguments.items()
                    if k != 'self' and not k.startswith('_')
                }, sort_keys=True)
                
                # Construire la clé de cache
                cache_key = f"{tenant_id}:{func.__module__}:{func.__name__}:{arg_str}"
            
            # Ajouter le préfixe "comm:" pour identifier le service
            cache_key = f"comm:{cache_key}"
            
            # Récupérer Redis
            redis_client = await get_redis()
            if redis_client is None:
                # Si Redis est désactivé, exécuter la fonction sans cache
                return await func(*args, **kwargs)
            
            # Essayer de récupérer depuis le cache
            try:
                cached_data = await redis_client.get(cache_key)
                if cached_data:
                    return json.loads(cached_data)
            except (redis.RedisError, json.JSONDecodeError) as e:
                # En cas d'erreur, logger et continuer sans cache
                print(f"Erreur de cache: {str(e)}")
                pass
            
            # Exécuter la fonction
            result = await func(*args, **kwargs)
            
            # Stocker le résultat dans le cache
            try:
                await redis_client.set(
                    cache_key,
                    json.dumps(result),
                    ex=expire
                )
            except (redis.RedisError, TypeError) as e:
                # En cas d'erreur, logger et continuer
                print(f"Erreur lors de la mise en cache: {str(e)}")
                pass
            
            return result
        
        return wrapper
    
    return decorator

async def invalidate_cache_for_tenant(tenant_id: str, pattern: str = "*") -> int:
    """
    Invalide toutes les entrées de cache pour un tenant spécifique
    
    Args:
        tenant_id: ID du tenant
        pattern: Modèle pour filtrer les clés à supprimer
    
    Returns:
        Nombre de clés supprimées
    """
    redis_client = await get_redis()
    if redis_client is None:
        return 0
    
    try:
        # Construire le modèle de clé tenant-aware
        key_pattern = f"comm:{tenant_id}:{pattern}"
        
        # Trouver toutes les clés correspondantes
        cursor = b'0'
        count = 0
        
        while cursor:
            cursor, keys = await redis_client.scan(cursor=cursor, match=key_pattern, count=100)
            if keys:
                count += await redis_client.delete(*keys)
            
            if cursor == b'0':
                break
        
        return count
    except redis.RedisError as e:
        print(f"Erreur lors de l'invalidation du cache: {str(e)}")
        return 0


async def get_cache(key: str, tenant_id: str) -> Optional[Any]:
    """
    Récupère une valeur du cache
    
    Args:
        key: Clé de cache
        tenant_id: ID du tenant
        
    Returns:
        Valeur mise en cache ou None si non trouvée
    """
    redis_client = await get_redis()
    if redis_client is None:
        return None
    
    try:
        # Préfixer la clé avec le tenant_id et le service
        full_key = f"comm:{tenant_id}:{key}"
        
        # Récupérer depuis Redis
        cached_data = await redis_client.get(full_key)
        if cached_data:
            return json.loads(cached_data)
        return None
    except (redis.RedisError, json.JSONDecodeError) as e:
        print(f"Erreur lors de la récupération depuis le cache: {str(e)}")
        return None


async def set_cache(key: str, value: Any, tenant_id: str, expire: int = 60) -> bool:
    """
    Stocke une valeur dans le cache
    
    Args:
        key: Clé de cache
        value: Valeur à mettre en cache
        tenant_id: ID du tenant
        expire: Durée d'expiration en secondes
        
    Returns:
        True si l'opération a réussi, False sinon
    """
    redis_client = await get_redis()
    if redis_client is None:
        return False
    
    try:
        # Préfixer la clé avec le tenant_id et le service
        full_key = f"comm:{tenant_id}:{key}"
        
        # Stocker dans Redis
        await redis_client.set(
            full_key,
            json.dumps(value),
            ex=expire
        )
        return True
    except (redis.RedisError, TypeError) as e:
        print(f"Erreur lors de la mise en cache: {str(e)}")
        return False
