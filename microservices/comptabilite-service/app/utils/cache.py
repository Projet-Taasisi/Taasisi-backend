"""
Utilitaires pour le cache Redis avec support multi-tenant
"""
import os
import json
import redis.asyncio as redis
from functools import wraps
from typing import Optional, Callable, Dict, Any, Union
import inspect
import hashlib
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Configuration Redis
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/2")  # DB 2 pour comptabilité
REDIS_ENABLED = os.getenv("REDIS_ENABLED", "true").lower() == "true"

# Pool de connexions Redis global
redis_pool = None

async def init_redis_pool() -> Optional[redis.Redis]:
    """
    Initialise le pool de connexions Redis
    """
    global redis_pool
    if not REDIS_ENABLED:
        return None
    
    if redis_pool is None:
        try:
            redis_pool = redis.from_url(REDIS_URL, decode_responses=True)
            # Tester la connexion
            await redis_pool.ping()
            print(f"✅ Redis connecté sur {REDIS_URL}")
        except redis.ConnectionError as e:
            print(f"❌ Erreur connexion Redis: {e}")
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
    Récupère une instance Redis
    """
    if not REDIS_ENABLED:
        return None
    
    if redis_pool is None:
        await init_redis_pool()
    
    return redis_pool

def generate_cache_key(tenant_id: str, prefix: str, *args, **kwargs) -> str:
    """
    Génère une clé de cache unique pour un tenant
    """
    # Créer un hash des arguments pour éviter les clés trop longues
    args_str = json.dumps([str(arg) for arg in args], sort_keys=True)
    kwargs_str = json.dumps(kwargs, sort_keys=True, default=str)
    combined = f"{args_str}:{kwargs_str}"
    args_hash = hashlib.md5(combined.encode()).hexdigest()[:8]
    
    return f"comptabilite:{tenant_id}:{prefix}:{args_hash}"

def tenant_aware_cache(*, expire: int = 300, key_prefix: str = "default"):
    """
    Décorateur pour mettre en cache les résultats des fonctions en tenant compte du tenant_id
    
    Args:
        expire: Durée d'expiration du cache en secondes (défaut: 5 minutes)
        key_prefix: Préfixe pour la clé de cache
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            redis_client = await get_redis()
            if not redis_client:
                # Si Redis n'est pas disponible, exécuter directement la fonction
                return await func(*args, **kwargs)
            
            # Extraire le tenant_id des arguments
            tenant_id = None
            
            # Chercher tenant_id dans les kwargs
            if 'tenant_id' in kwargs:
                tenant_id = kwargs['tenant_id']
            else:
                # Chercher dans les arguments positionnels (souvent dans Request)
                for arg in args:
                    if hasattr(arg, 'headers') and 'X-Tenant-ID' in arg.headers:
                        tenant_id = arg.headers['X-Tenant-ID']
                        break
            
            if not tenant_id:
                # Si pas de tenant_id trouvé, ne pas utiliser le cache
                return await func(*args, **kwargs)
            
            # Générer la clé de cache
            cache_key = generate_cache_key(tenant_id, key_prefix, *args, **kwargs)
            
            try:
                # Essayer de récupérer depuis le cache
                cached_result = await redis_client.get(cache_key)
                if cached_result:
                    return json.loads(cached_result)
                
                # Si pas en cache, exécuter la fonction
                result = await func(*args, **kwargs)
                
                # Mettre en cache le résultat
                await redis_client.setex(
                    cache_key, 
                    expire, 
                    json.dumps(result, default=str)
                )
                
                return result
                
            except Exception as e:
                # En cas d'erreur Redis, exécuter directement la fonction
                print(f"Erreur cache Redis: {e}")
                return await func(*args, **kwargs)
        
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
    if not redis_client:
        return 0
    
    try:
        # Pattern pour les clés du tenant
        search_pattern = f"comptabilite:{tenant_id}:{pattern}"
        
        # Trouver toutes les clés correspondantes
        keys = await redis_client.keys(search_pattern)
        
        if keys:
            # Supprimer toutes les clés trouvées
            deleted_count = await redis_client.delete(*keys)
            print(f"🗑️ Cache invalidé: {deleted_count} clés supprimées pour {tenant_id}")
            return deleted_count
        
        return 0
        
    except Exception as e:
        print(f"Erreur invalidation cache: {e}")
        return 0

async def get_cache_stats(tenant_id: str) -> Dict[str, Any]:
    """
    Récupère les statistiques du cache pour un tenant
    """
    redis_client = await get_redis()
    if not redis_client:
        return {"cache_enabled": False}
    
    try:
        # Compter les clés du tenant
        pattern = f"comptabilite:{tenant_id}:*"
        keys = await redis_client.keys(pattern)
        
        # Informations Redis générales
        info = await redis_client.info()
        
        return {
            "cache_enabled": True,
            "tenant_keys_count": len(keys),
            "redis_memory_used": info.get("used_memory_human", "N/A"),
            "redis_connected_clients": info.get("connected_clients", 0),
            "redis_total_commands_processed": info.get("total_commands_processed", 0)
        }
        
    except Exception as e:
        return {"cache_enabled": False, "error": str(e)}

# Décorateurs spécialisés pour les endpoints de comptabilité
def cache_configurations_frais(expire: int = 3600):  # 1 heure
    """Cache pour les configurations de frais (changent rarement)"""
    return tenant_aware_cache(expire=expire, key_prefix="config_frais")

def cache_statistiques(expire: int = 900):  # 15 minutes
    """Cache pour les statistiques (calculs coûteux)"""
    return tenant_aware_cache(expire=expire, key_prefix="stats")

def cache_verification_paiement(expire: int = 300):  # 5 minutes
    """Cache pour les vérifications de paiement (consultées fréquemment)"""
    return tenant_aware_cache(expire=expire, key_prefix="verif_paiement")

def cache_factures_list(expire: int = 600):  # 10 minutes
    """Cache pour les listes de factures"""
    return tenant_aware_cache(expire=expire, key_prefix="factures_list")
