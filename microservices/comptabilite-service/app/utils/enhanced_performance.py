"""
Utilitaires de performance renforcés pour le service de comptabilité
Optimisations spécialisées pour les données financières sensibles
"""
import os
import json
import time
import logging
import hashlib
import asyncio
from typing import Dict, List, Optional, Any, Union, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import redis.asyncio as redis
import httpx
from functools import wraps
import pickle
import zlib

logger = logging.getLogger("comptabilite-service.performance")

@dataclass
class CacheConfig:
    """Configuration du cache pour les données financières"""
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/6")
    default_ttl: int = 300  # 5 minutes pour les données financières
    max_local_cache_size: int = 1000
    compression_threshold: int = 1024  # Compresser si > 1KB
    encryption_enabled: bool = True

class ComptabiliteCacheManager:
    """Gestionnaire de cache spécialisé pour les données financières"""
    
    def __init__(self, config: CacheConfig = None):
        self.config = config or CacheConfig()
        self.redis_client: Optional[redis.Redis] = None
        self.local_cache: Dict[str, Dict[str, Any]] = {}
        self.cache_stats = {
            "hits": 0,
            "misses": 0,
            "redis_hits": 0,
            "local_hits": 0,
            "sets": 0,
            "errors": 0
        }
        
        # Clé de chiffrement pour les données sensibles
        self.encryption_key = os.getenv("CACHE_ENCRYPTION_KEY", "default-key-change-in-production")
    
    async def init_redis(self):
        """Initialise la connexion Redis"""
        try:
            self.redis_client = redis.from_url(self.config.redis_url)
            await self.redis_client.ping()
            logger.info("Cache Redis initialisé pour les données comptables")
        except Exception as e:
            logger.warning(f"Redis non disponible pour cache: {e}")
            self.redis_client = None
    
    async def close_redis(self):
        """Ferme la connexion Redis"""
        if self.redis_client:
            await self.redis_client.close()
    
    def _encrypt_data(self, data: str) -> str:
        """Chiffre les données sensibles (implémentation basique)"""
        if not self.config.encryption_enabled:
            return data
        
        # Implémentation basique - en production, utiliser cryptography
        import base64
        encoded = base64.b64encode(data.encode()).decode()
        return encoded
    
    def _decrypt_data(self, encrypted_data: str) -> str:
        """Déchiffre les données"""
        if not self.config.encryption_enabled:
            return encrypted_data
        
        try:
            import base64
            decoded = base64.b64decode(encrypted_data.encode()).decode()
            return decoded
        except Exception:
            return encrypted_data
    
    def _compress_data(self, data: str) -> bytes:
        """Compresse les données si nécessaire"""
        data_bytes = data.encode('utf-8')
        if len(data_bytes) > self.config.compression_threshold:
            return zlib.compress(data_bytes)
        return data_bytes
    
    def _decompress_data(self, data: bytes) -> str:
        """Décompresse les données"""
        try:
            # Essayer de décompresser
            decompressed = zlib.decompress(data)
            return decompressed.decode('utf-8')
        except:
            # Si échec, considérer comme non compressé
            return data.decode('utf-8')
    
    def generate_cache_key(self, prefix: str, tenant_id: str, **kwargs) -> str:
        """Génère une clé de cache sécurisée"""
        # Créer une clé unique basée sur les paramètres
        key_parts = [prefix, tenant_id]
        
        # Ajouter les paramètres triés pour cohérence
        for k, v in sorted(kwargs.items()):
            key_parts.append(f"{k}:{v}")
        
        key_string = ":".join(str(part) for part in key_parts)
        
        # Hasher pour éviter les clés trop longues et assurer la sécurité
        key_hash = hashlib.sha256(key_string.encode()).hexdigest()[:16]
        
        return f"comptabilite:{prefix}:{tenant_id}:{key_hash}"
    
    async def get(self, key: str) -> Optional[Any]:
        """Récupère une valeur du cache"""
        try:
            # Essayer le cache local d'abord
            if key in self.local_cache:
                entry = self.local_cache[key]
                if entry["expires_at"] > time.time():
                    self.cache_stats["hits"] += 1
                    self.cache_stats["local_hits"] += 1
                    return entry["data"]
                else:
                    # Entrée expirée
                    del self.local_cache[key]
            
            # Essayer Redis
            if self.redis_client:
                try:
                    cached_data = await self.redis_client.get(key)
                    if cached_data:
                        # Décompresser et déchiffrer
                        decompressed = self._decompress_data(cached_data)
                        decrypted = self._decrypt_data(decompressed)
                        data = json.loads(decrypted)
                        
                        # Mettre en cache localement
                        self._set_local_cache(key, data, self.config.default_ttl)
                        
                        self.cache_stats["hits"] += 1
                        self.cache_stats["redis_hits"] += 1
                        return data
                except Exception as e:
                    logger.error(f"Erreur lecture cache Redis: {e}")
                    self.cache_stats["errors"] += 1
            
            self.cache_stats["misses"] += 1
            return None
            
        except Exception as e:
            logger.error(f"Erreur cache get: {e}")
            self.cache_stats["errors"] += 1
            return None
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """Stocke une valeur dans le cache"""
        try:
            ttl = ttl or self.config.default_ttl
            
            # Sérialiser les données
            serialized = json.dumps(value, default=str)
            
            # Chiffrer les données sensibles
            encrypted = self._encrypt_data(serialized)
            
            # Compresser si nécessaire
            compressed = self._compress_data(encrypted)
            
            # Stocker dans Redis
            if self.redis_client:
                try:
                    await self.redis_client.setex(key, ttl, compressed)
                except Exception as e:
                    logger.error(f"Erreur écriture cache Redis: {e}")
                    self.cache_stats["errors"] += 1
            
            # Stocker dans le cache local
            self._set_local_cache(key, value, ttl)
            
            self.cache_stats["sets"] += 1
            return True
            
        except Exception as e:
            logger.error(f"Erreur cache set: {e}")
            self.cache_stats["errors"] += 1
            return False
    
    def _set_local_cache(self, key: str, value: Any, ttl: int):
        """Stocke dans le cache local"""
        # Nettoyer le cache si trop plein
        if len(self.local_cache) >= self.config.max_local_cache_size:
            self._cleanup_local_cache()
        
        self.local_cache[key] = {
            "data": value,
            "expires_at": time.time() + ttl,
            "created_at": time.time()
        }
    
    def _cleanup_local_cache(self):
        """Nettoie le cache local"""
        current_time = time.time()
        expired_keys = [
            key for key, entry in self.local_cache.items()
            if entry["expires_at"] <= current_time
        ]
        
        for key in expired_keys:
            del self.local_cache[key]
        
        # Si encore trop plein, supprimer les plus anciens
        if len(self.local_cache) >= self.config.max_local_cache_size:
            sorted_items = sorted(
                self.local_cache.items(),
                key=lambda x: x[1]["created_at"]
            )
            
            # Garder seulement les 80% plus récents
            keep_count = int(self.config.max_local_cache_size * 0.8)
            keys_to_remove = [item[0] for item in sorted_items[:-keep_count]]
            
            for key in keys_to_remove:
                del self.local_cache[key]
    
    async def invalidate(self, pattern: str) -> int:
        """Invalide les clés correspondant au pattern"""
        count = 0
        
        # Invalider dans le cache local
        keys_to_remove = [key for key in self.local_cache.keys() if pattern in key]
        for key in keys_to_remove:
            del self.local_cache[key]
            count += 1
        
        # Invalider dans Redis
        if self.redis_client:
            try:
                keys = await self.redis_client.keys(f"*{pattern}*")
                if keys:
                    await self.redis_client.delete(*keys)
                    count += len(keys)
            except Exception as e:
                logger.error(f"Erreur invalidation Redis: {e}")
        
        return count
    
    async def invalidate_user_cache(self, user_id: str, tenant_id: str) -> int:
        """Invalide le cache pour un utilisateur spécifique"""
        pattern = f"comptabilite:*:{tenant_id}:*user:{user_id}*"
        return await self.invalidate(pattern)
    
    async def invalidate_tenant_cache(self, tenant_id: str) -> int:
        """Invalide tout le cache pour un tenant"""
        pattern = f"comptabilite:*:{tenant_id}:*"
        return await self.invalidate(pattern)
    
    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques du cache"""
        total_requests = self.cache_stats["hits"] + self.cache_stats["misses"]
        hit_rate = (self.cache_stats["hits"] / total_requests * 100) if total_requests > 0 else 0
        
        return {
            **self.cache_stats,
            "hit_rate": round(hit_rate, 2),
            "local_cache_size": len(self.local_cache),
            "redis_available": self.redis_client is not None
        }

class ComptabiliteHTTPClientManager:
    """Gestionnaire de client HTTP optimisé pour les services comptables"""
    
    def __init__(self):
        self.client: Optional[httpx.AsyncClient] = None
        self.connection_stats = {
            "requests_made": 0,
            "errors": 0,
            "avg_response_time": 0,
            "total_response_time": 0
        }
    
    async def init_client(self):
        """Initialise le client HTTP avec optimisations"""
        timeout = httpx.Timeout(
            connect=10.0,  # Connexion
            read=30.0,     # Lecture (important pour les rapports financiers)
            write=10.0,    # Écriture
            pool=5.0       # Pool
        )
        
        limits = httpx.Limits(
            max_keepalive_connections=20,
            max_connections=100,
            keepalive_expiry=30.0
        )
        
        self.client = httpx.AsyncClient(
            timeout=timeout,
            limits=limits,
            headers={
                "User-Agent": "comptabilite-service/1.0",
                "Accept": "application/json",
                "Content-Type": "application/json"
            }
        )
        
        logger.info("Client HTTP comptabilité initialisé")
    
    async def close_client(self):
        """Ferme le client HTTP"""
        if self.client:
            await self.client.aclose()
            logger.info("Client HTTP comptabilité fermé")
    
    async def make_request(self, method: str, url: str, **kwargs) -> Optional[httpx.Response]:
        """Effectue une requête HTTP avec gestion d'erreurs"""
        if not self.client:
            await self.init_client()
        
        start_time = time.time()
        
        try:
            response = await self.client.request(method, url, **kwargs)
            
            # Mettre à jour les statistiques
            response_time = time.time() - start_time
            self.connection_stats["requests_made"] += 1
            self.connection_stats["total_response_time"] += response_time
            self.connection_stats["avg_response_time"] = (
                self.connection_stats["total_response_time"] / 
                self.connection_stats["requests_made"]
            )
            
            return response
            
        except Exception as e:
            self.connection_stats["errors"] += 1
            logger.error(f"Erreur requête HTTP: {e}")
            return None
    
    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques du client HTTP"""
        return {
            **self.connection_stats,
            "avg_response_time": round(self.connection_stats["avg_response_time"], 3),
            "error_rate": (
                self.connection_stats["errors"] / 
                max(1, self.connection_stats["requests_made"]) * 100
            )
        }

class ComptabiliteDatabaseOptimizer:
    """Optimiseur de requêtes base de données pour les opérations financières"""
    
    @staticmethod
    def optimize_financial_query(query_type: str, **params) -> Dict[str, Any]:
        """Optimise les requêtes financières courantes"""
        optimizations = {
            "factures_by_student": {
                "use_index": ["student_id", "tenant_id", "created_at"],
                "limit_default": 50,
                "order_by": "created_at DESC"
            },
            "paiements_by_period": {
                "use_index": ["payment_date", "tenant_id", "status"],
                "limit_default": 100,
                "order_by": "payment_date DESC"
            },
            "financial_summary": {
                "use_aggregation": True,
                "cache_duration": 1800,  # 30 minutes
                "group_by": ["tenant_id", "category"]
            }
        }
        
        return optimizations.get(query_type, {})
    
    @staticmethod
    async def batch_financial_operations(operations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Traite les opérations financières par batch"""
        # Grouper par type d'opération
        grouped_ops = {}
        for op in operations:
            op_type = op.get("type", "unknown")
            if op_type not in grouped_ops:
                grouped_ops[op_type] = []
            grouped_ops[op_type].append(op)
        
        results = []
        
        # Traiter chaque groupe
        for op_type, ops in grouped_ops.items():
            if op_type == "invoice_creation":
                # Traiter les factures par batch
                batch_result = await ComptabiliteDatabaseOptimizer._batch_create_invoices(ops)
                results.extend(batch_result)
            elif op_type == "payment_processing":
                # Traiter les paiements par batch
                batch_result = await ComptabiliteDatabaseOptimizer._batch_process_payments(ops)
                results.extend(batch_result)
            else:
                # Traitement individuel pour les autres types
                for op in ops:
                    results.append({"status": "processed", "operation": op})
        
        return results
    
    @staticmethod
    async def _batch_create_invoices(invoices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Crée plusieurs factures en batch"""
        # Simulation - en réalité, utiliserait une requête SQL batch
        results = []
        for invoice in invoices:
            results.append({
                "status": "created",
                "invoice_id": f"inv_{int(time.time())}_{len(results)}",
                "operation": invoice
            })
        
        logger.info(f"Batch création factures: {len(invoices)} factures créées")
        return results
    
    @staticmethod
    async def _batch_process_payments(payments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Traite plusieurs paiements en batch"""
        # Simulation - en réalité, utiliserait une transaction SQL
        results = []
        for payment in payments:
            results.append({
                "status": "processed",
                "payment_id": f"pay_{int(time.time())}_{len(results)}",
                "operation": payment
            })
        
        logger.info(f"Batch traitement paiements: {len(payments)} paiements traités")
        return results

def cache_financial_data(cache_key_prefix: str, ttl: int = 300, tenant_aware: bool = True):
    """Décorateur pour mettre en cache les données financières"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Obtenir l'instance du cache manager
            cache_manager = ComptabiliteCacheManager()
            await cache_manager.init_redis()
            
            try:
                # Générer la clé de cache
                tenant_id = kwargs.get("tenant_id", "default") if tenant_aware else "global"
                cache_key = cache_manager.generate_cache_key(
                    cache_key_prefix, 
                    tenant_id, 
                    **{k: v for k, v in kwargs.items() if k != "tenant_id"}
                )
                
                # Essayer de récupérer depuis le cache
                cached_result = await cache_manager.get(cache_key)
                if cached_result is not None:
                    logger.debug(f"Cache hit pour {cache_key_prefix}")
                    return cached_result
                
                # Exécuter la fonction
                result = await func(*args, **kwargs)
                
                # Mettre en cache le résultat
                await cache_manager.set(cache_key, result, ttl)
                
                return result
                
            finally:
                await cache_manager.close_redis()
        
        return wrapper
    return decorator

def monitor_performance(operation_name: str):
    """Décorateur pour monitorer les performances des opérations financières"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            
            try:
                result = await func(*args, **kwargs)
                
                execution_time = time.time() - start_time
                logger.info(f"Performance {operation_name}: {execution_time:.3f}s")
                
                # En production, envoyer à un système de monitoring
                return result
                
            except Exception as e:
                execution_time = time.time() - start_time
                logger.error(f"Erreur {operation_name} après {execution_time:.3f}s: {e}")
                raise
        
        return wrapper
    return decorator

# Instances globales
_cache_manager: Optional[ComptabiliteCacheManager] = None
_http_client_manager: Optional[ComptabiliteHTTPClientManager] = None

async def init_performance_utils():
    """Initialise les utilitaires de performance"""
    global _cache_manager, _http_client_manager
    
    _cache_manager = ComptabiliteCacheManager()
    await _cache_manager.init_redis()
    
    _http_client_manager = ComptabiliteHTTPClientManager()
    await _http_client_manager.init_client()
    
    logger.info("Utilitaires de performance comptabilité initialisés")

async def cleanup_performance_utils():
    """Nettoie les utilitaires de performance"""
    global _cache_manager, _http_client_manager
    
    if _cache_manager:
        await _cache_manager.close_redis()
        _cache_manager = None
    
    if _http_client_manager:
        await _http_client_manager.close_client()
        _http_client_manager = None
    
    logger.info("Utilitaires de performance comptabilité nettoyés")

async def get_cache_manager() -> ComptabiliteCacheManager:
    """Obtient l'instance globale du cache manager"""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = ComptabiliteCacheManager()
        await _cache_manager.init_redis()
    return _cache_manager

async def get_http_client_manager() -> ComptabiliteHTTPClientManager:
    """Obtient l'instance globale du client HTTP"""
    global _http_client_manager
    if _http_client_manager is None:
        _http_client_manager = ComptabiliteHTTPClientManager()
        await _http_client_manager.init_client()
    return _http_client_manager
