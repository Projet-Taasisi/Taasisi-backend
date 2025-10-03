"""
Utilitaires d'optimisation des performances pour le service de communication
Connection pooling, cache intelligent et optimisations de requêtes
"""
import asyncio
import httpx
from typing import Optional, Dict, Any, List
import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import logging
import time
from functools import wraps
import json
import hashlib

logger = logging.getLogger(__name__)

# Client HTTP global avec connection pooling
_http_client: Optional[httpx.AsyncClient] = None

async def get_http_client() -> httpx.AsyncClient:
    """
    Retourne un client HTTP partagé avec connection pooling optimisé
    """
    global _http_client
    if _http_client is None:
        # Configuration optimisée pour les microservices
        limits = httpx.Limits(
            max_keepalive_connections=20,
            max_connections=100,
            keepalive_expiry=30.0
        )
        
        timeout = httpx.Timeout(
            connect=5.0,
            read=30.0,
            write=10.0,
            pool=5.0
        )
        
        _http_client = httpx.AsyncClient(
            limits=limits,
            timeout=timeout,
            http2=True,  # Support HTTP/2 pour de meilleures performances
            follow_redirects=True
        )
    
    return _http_client

async def close_http_client():
    """Ferme le client HTTP partagé"""
    global _http_client
    if _http_client:
        await _http_client.aclose()
        _http_client = None

# Cache Redis optimisé
class CacheManager:
    """
    Gestionnaire de cache intelligent avec invalidation automatique
    """
    
    def __init__(self, redis_client: Optional[redis.Redis] = None):
        self.redis_client = redis_client
        self.local_cache: Dict[str, Dict] = {}  # Cache local en fallback
        self.cache_stats = {"hits": 0, "misses": 0, "errors": 0}
    
    def generate_cache_key(self, prefix: str, *args, **kwargs) -> str:
        """Génère une clé de cache unique et déterministe"""
        key_data = f"{prefix}:{':'.join(map(str, args))}"
        if kwargs:
            sorted_kwargs = sorted(kwargs.items())
            key_data += f":{':'.join(f'{k}={v}' for k, v in sorted_kwargs)}"
        
        # Hash pour éviter les clés trop longues
        return f"comm:{hashlib.md5(key_data.encode()).hexdigest()[:16]}"
    
    async def get(self, key: str) -> Optional[Any]:
        """Récupère une valeur du cache"""
        try:
            if self.redis_client:
                value = await self.redis_client.get(key)
                if value:
                    self.cache_stats["hits"] += 1
                    return json.loads(value)
                else:
                    self.cache_stats["misses"] += 1
                    return None
            else:
                # Fallback cache local
                if key in self.local_cache:
                    cache_entry = self.local_cache[key]
                    if cache_entry["expires"] > time.time():
                        self.cache_stats["hits"] += 1
                        return cache_entry["value"]
                    else:
                        del self.local_cache[key]
                
                self.cache_stats["misses"] += 1
                return None
        except Exception as e:
            logger.error(f"Erreur cache get: {e}")
            self.cache_stats["errors"] += 1
            return None
    
    async def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """Stocke une valeur dans le cache"""
        try:
            if self.redis_client:
                serialized = json.dumps(value, default=str)
                await self.redis_client.setex(key, ttl, serialized)
                return True
            else:
                # Fallback cache local
                self.local_cache[key] = {
                    "value": value,
                    "expires": time.time() + ttl
                }
                return True
        except Exception as e:
            logger.error(f"Erreur cache set: {e}")
            self.cache_stats["errors"] += 1
            return False
    
    async def delete(self, key: str) -> bool:
        """Supprime une clé du cache"""
        try:
            if self.redis_client:
                await self.redis_client.delete(key)
            else:
                self.local_cache.pop(key, None)
            return True
        except Exception as e:
            logger.error(f"Erreur cache delete: {e}")
            return False
    
    async def invalidate_pattern(self, pattern: str) -> int:
        """Invalide toutes les clés correspondant au pattern"""
        try:
            if self.redis_client:
                keys = await self.redis_client.keys(pattern)
                if keys:
                    await self.redis_client.delete(*keys)
                    return len(keys)
            else:
                # Pour le cache local, on supprime les clés qui matchent
                keys_to_delete = [k for k in self.local_cache.keys() if pattern.replace("*", "") in k]
                for key in keys_to_delete:
                    del self.local_cache[key]
                return len(keys_to_delete)
            return 0
        except Exception as e:
            logger.error(f"Erreur invalidation cache: {e}")
            return 0
    
    def get_stats(self) -> Dict[str, int]:
        """Retourne les statistiques du cache"""
        total = self.cache_stats["hits"] + self.cache_stats["misses"]
        hit_rate = (self.cache_stats["hits"] / total * 100) if total > 0 else 0
        
        return {
            **self.cache_stats,
            "total_requests": total,
            "hit_rate_percent": round(hit_rate, 2)
        }

# Instance globale du cache manager
cache_manager = CacheManager()

async def init_cache_manager(redis_client: Optional[redis.Redis] = None):
    """Initialise le gestionnaire de cache"""
    global cache_manager
    cache_manager = CacheManager(redis_client)

def cache_result(ttl: int = 300, key_prefix: str = "default"):
    """
    Décorateur pour mettre en cache les résultats de fonction
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Générer la clé de cache
            cache_key = cache_manager.generate_cache_key(
                f"{key_prefix}:{func.__name__}", *args, **kwargs
            )
            
            # Essayer de récupérer depuis le cache
            cached_result = await cache_manager.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # Exécuter la fonction et mettre en cache
            result = await func(*args, **kwargs)
            await cache_manager.set(cache_key, result, ttl)
            
            return result
        return wrapper
    return decorator

def measure_performance(operation_name: str):
    """
    Décorateur pour mesurer les performances des opérations
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                execution_time = time.time() - start_time
                logger.info(f"Performance {operation_name}: {execution_time:.3f}s")
                return result
            except Exception as e:
                execution_time = time.time() - start_time
                logger.error(f"Performance {operation_name} (ERROR): {execution_time:.3f}s - {e}")
                raise
        return wrapper
    return decorator

class DatabaseOptimizer:
    """
    Optimiseur de requêtes de base de données
    """
    
    @staticmethod
    async def execute_batch_query(
        db: AsyncSession, 
        query: str, 
        params_list: List[Dict[str, Any]]
    ) -> List[Any]:
        """
        Exécute une requête en batch pour optimiser les performances
        """
        if not params_list:
            return []
        
        try:
            # Utiliser executemany pour les opérations en batch
            result = await db.execute(text(query), params_list)
            await db.commit()
            return result.fetchall() if result.returns_rows else []
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur batch query: {e}")
            raise
    
    @staticmethod
    async def execute_optimized_select(
        db: AsyncSession,
        base_query: str,
        filters: Dict[str, Any],
        limit: int = 100,
        offset: int = 0
    ) -> List[Any]:
        """
        Exécute une requête SELECT optimisée avec filtres dynamiques
        """
        conditions = []
        params = {"limit": limit, "offset": offset}
        
        # Construire les conditions dynamiquement
        for key, value in filters.items():
            if value is not None:
                conditions.append(f"{key} = :{key}")
                params[key] = value
        
        # Assembler la requête finale
        final_query = base_query
        if conditions:
            final_query += " WHERE " + " AND ".join(conditions)
        
        final_query += " LIMIT :limit OFFSET :offset"
        
        try:
            result = await db.execute(text(final_query), params)
            return result.fetchall()
        except Exception as e:
            logger.error(f"Erreur requête optimisée: {e}")
            raise

# Optimisations spécifiques aux communications
class CommunicationOptimizer:
    """
    Optimisations spécifiques au service de communication
    """
    
    @staticmethod
    @cache_result(ttl=600, key_prefix="comm_stats")
    async def get_communication_stats(db: AsyncSession, tenant_id: str) -> Dict[str, Any]:
        """
        Récupère les statistiques de communication avec mise en cache
        """
        query = """
        SELECT 
            COUNT(*) as total_communications,
            COUNT(CASE WHEN statut = 'envoye' THEN 1 END) as sent_count,
            COUNT(CASE WHEN statut = 'lu' THEN 1 END) as read_count,
            COUNT(CASE WHEN date_creation >= NOW() - INTERVAL '24 hours' THEN 1 END) as today_count
        FROM communications 
        WHERE tenant_id = :tenant_id
        """
        
        result = await db.execute(text(query), {"tenant_id": tenant_id})
        row = result.fetchone()
        
        return {
            "total_communications": row.total_communications,
            "sent_count": row.sent_count,
            "read_count": row.read_count,
            "today_count": row.today_count,
            "read_rate": (row.read_count / row.sent_count * 100) if row.sent_count > 0 else 0
        }
    
    @staticmethod
    async def bulk_mark_as_read(
        db: AsyncSession, 
        communication_ids: List[int], 
        user_id: int, 
        tenant_id: str
    ) -> int:
        """
        Marque plusieurs communications comme lues en une seule opération
        """
        if not communication_ids:
            return 0
        
        query = """
        UPDATE receptions_communication 
        SET est_lu = true, date_lecture = NOW()
        WHERE communication_id = ANY(:comm_ids) 
        AND destinataire_id = :user_id 
        AND tenant_id = :tenant_id
        AND est_lu = false
        """
        
        try:
            result = await db.execute(text(query), {
                "comm_ids": communication_ids,
                "user_id": user_id,
                "tenant_id": tenant_id
            })
            await db.commit()
            
            # Invalider le cache des notifications pour cet utilisateur
            await cache_manager.invalidate_pattern(f"comm:*user:{user_id}*")
            
            return result.rowcount
        except Exception as e:
            await db.rollback()
            logger.error(f"Erreur bulk mark as read: {e}")
            raise

# Initialisation des optimisations
async def init_performance_optimizations(redis_client: Optional[redis.Redis] = None):
    """
    Initialise tous les composants d'optimisation des performances
    """
    await init_cache_manager(redis_client)
    logger.info("Optimisations de performance initialisées")

async def cleanup_performance_resources():
    """
    Nettoie les ressources d'optimisation des performances
    """
    await close_http_client()
    logger.info("Ressources de performance nettoyées")
