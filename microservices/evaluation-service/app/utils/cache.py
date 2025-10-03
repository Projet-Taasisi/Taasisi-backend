"""
Utilitaires pour le cache Redis avec support multi-tenant
"""
import os
import json
import redis.asyncio as redis
from functools import wraps
from typing import Optional, Callable, Dict, Any
import inspect
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration Redis
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/1")
REDIS_ENABLED = os.getenv("REDIS_ENABLED", "true").lower() == "true"

# Configuration cache par défaut
DEFAULT_CACHE_TTL = int(os.getenv("CACHE_TTL", "300"))  # 5 minutes
LONG_CACHE_TTL = int(os.getenv("LONG_CACHE_TTL", "3600"))  # 1 heure
SHORT_CACHE_TTL = int(os.getenv("SHORT_CACHE_TTL", "60"))  # 1 minute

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

async def is_redis_connected() -> bool:
    """
    Vérifie si Redis est connecté
    
    Returns:
        bool: True si connecté, False sinon
    """
    if not REDIS_ENABLED:
        return False
    
    try:
        redis_client = await get_redis()
        if redis_client is None:
            return False
        await redis_client.ping()
        return True
    except (redis.ConnectionError, redis.RedisError):
        return False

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
            
            # Ajouter le préfixe "eval:" pour identifier le service
            cache_key = f"eval:{cache_key}"
            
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
        key_pattern = f"eval:{tenant_id}:{pattern}"
        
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

# Décorateurs de cache spécialisés pour différents types d'endpoints
def cache_evaluations(expire: int = DEFAULT_CACHE_TTL):
    """Cache pour les endpoints d'évaluations"""
    return tenant_aware_cache(expire=expire)

def cache_notes(expire: int = SHORT_CACHE_TTL):
    """Cache pour les endpoints de notes (courte durée car données sensibles)"""
    return tenant_aware_cache(expire=expire)

def cache_bulletins(expire: int = LONG_CACHE_TTL):
    """Cache pour les bulletins (longue durée car calculs coûteux)"""
    return tenant_aware_cache(expire=expire)

def cache_periodes(expire: int = LONG_CACHE_TTL):
    """Cache pour les périodes académiques (longue durée car peu de changements)"""
    return tenant_aware_cache(expire=expire)
