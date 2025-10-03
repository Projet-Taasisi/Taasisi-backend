"""
Gestionnaire de cache avancé pour le service de communication.
Fournit des fonctionnalités de mise en cache pour améliorer les performances
des requêtes fréquentes.
"""
import json
import logging
import hashlib
import time
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Union, Set
import redis
from fastapi import Request, Depends
from app.db.database import get_db
from sqlalchemy.orm import Session

# Configuration du logger
logger = logging.getLogger("communication-service.cache")

# Configuration de Redis
REDIS_HOST = "localhost"  # À remplacer par la configuration réelle
REDIS_PORT = 6379
REDIS_DB = 0
REDIS_PASSWORD = None  # À remplacer par le mot de passe réel si nécessaire

# Création du client Redis
try:
    redis_client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        password=REDIS_PASSWORD,
        decode_responses=True
    )
    # Vérifier la connexion
    redis_client.ping()
    logger.info("Connexion Redis établie avec succès")
except redis.ConnectionError as e:
    logger.error(f"Erreur de connexion à Redis: {str(e)}")
    # Utiliser un faux client pour le développement
    class FakeRedis:
        def __init__(self):
            self.cache = {}
            
        def get(self, key):
            return self.cache.get(key)
            
        def set(self, key, value, ex=None):
            self.cache[key] = value
            
        def delete(self, key):
            if key in self.cache:
                del self.cache[key]
                
        def keys(self, pattern):
            return [k for k in self.cache.keys() if pattern.replace('*', '') in k]
            
        def expire(self, key, time):
            pass  # Pas d'expiration dans le faux client
    
    redis_client = FakeRedis()
    logger.warning("Utilisation d'un cache en mémoire de remplacement")


def generate_cache_key(prefix: str, args: tuple, kwargs: dict, 
                     tenant_id: Optional[str] = None) -> str:
    """
    Génère une clé de cache unique basée sur les arguments de fonction.
    
    Args:
        prefix: Préfixe pour le type de données
        args: Arguments positionnels
        kwargs: Arguments nommés
        tenant_id: ID du tenant pour l'isolation des données
        
    Returns:
        Une clé de cache unique
    """
    # Convertir les arguments en chaîne pour le hachage
    args_str = json.dumps(args, sort_keys=True)
    kwargs_str = json.dumps(kwargs, sort_keys=True)
    
    # Créer un hachage des arguments
    hash_input = f"{args_str}:{kwargs_str}"
    args_hash = hashlib.md5(hash_input.encode()).hexdigest()
    
    # Construire la clé avec le préfixe et le tenant_id pour l'isolation
    if tenant_id:
        return f"{tenant_id}:{prefix}:{args_hash}"
    else:
        return f"{prefix}:{args_hash}"


class CacheManager:
    """
    Gestionnaire de cache pour optimiser les performances des requêtes.
    Offre des méthodes pour mettre en cache et récupérer des données.
    """
    
    @staticmethod
    def get(key: str) -> Optional[Any]:
        """
        Récupère une valeur du cache.
        
        Args:
            key: Clé de cache
            
        Returns:
            La valeur mise en cache ou None si la clé n'existe pas
        """
        try:
            value = redis_client.get(key)
            if value:
                return json.loads(value)
            return None
        except Exception as e:
            logger.error(f"Erreur lors de la récupération depuis le cache: {str(e)}")
            return None
    
    @staticmethod
    def set(key: str, value: Any, ttl: int = 3600) -> bool:
        """
        Met une valeur en cache.
        
        Args:
            key: Clé de cache
            value: Valeur à mettre en cache
            ttl: Durée de vie en secondes (par défaut 1 heure)
            
        Returns:
            True si la mise en cache a réussi, False sinon
        """
        try:
            serialized = json.dumps(value)
            redis_client.set(key, serialized, ex=ttl)
            return True
        except Exception as e:
            logger.error(f"Erreur lors de la mise en cache: {str(e)}")
            return False
    
    @staticmethod
    def delete(key: str) -> bool:
        """
        Supprime une valeur du cache.
        
        Args:
            key: Clé de cache
            
        Returns:
            True si la suppression a réussi, False sinon
        """
        try:
            redis_client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Erreur lors de la suppression du cache: {str(e)}")
            return False
    
    @staticmethod
    def delete_pattern(pattern: str) -> bool:
        """
        Supprime toutes les clés correspondant à un modèle.
        
        Args:
            pattern: Modèle de clés à supprimer (ex: "user:*")
            
        Returns:
            True si la suppression a réussi, False sinon
        """
        try:
            keys = redis_client.keys(pattern)
            if keys:
                redis_client.delete(*keys)
            return True
        except Exception as e:
            logger.error(f"Erreur lors de la suppression par modèle: {str(e)}")
            return False
    
    @staticmethod
    def invalidate_tenant_cache(tenant_id: str, prefix: Optional[str] = None) -> bool:
        """
        Invalide tout le cache pour un tenant spécifique.
        
        Args:
            tenant_id: ID du tenant
            prefix: Préfixe optionnel pour cibler un type de données
            
        Returns:
            True si l'invalidation a réussi, False sinon
        """
        pattern = f"{tenant_id}:*" if prefix is None else f"{tenant_id}:{prefix}:*"
        return CacheManager.delete_pattern(pattern)


def cache(prefix: str, ttl: int = 3600):
    """
    Décorateur pour mettre en cache le résultat d'une fonction.
    
    Args:
        prefix: Préfixe pour le type de données
        ttl: Durée de vie en secondes (par défaut 1 heure)
    
    Returns:
        Le décorateur configuré
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extraire le tenant_id des kwargs ou de la requête
            tenant_id = None
            if 'tenant_id' in kwargs:
                tenant_id = kwargs['tenant_id']
            elif 'token' in kwargs and isinstance(kwargs['token'], dict):
                tenant_id = kwargs['token'].get('tenant_id')
            
            # Générer la clé de cache
            cache_key = generate_cache_key(prefix, args, kwargs, tenant_id)
            
            # Essayer de récupérer depuis le cache
            cached_result = CacheManager.get(cache_key)
            if cached_result is not None:
                logger.debug(f"Résultat récupéré depuis le cache: {cache_key}")
                return cached_result
            
            # Exécuter la fonction et mettre en cache le résultat
            result = await func(*args, **kwargs)
            CacheManager.set(cache_key, result, ttl)
            logger.debug(f"Résultat mis en cache: {cache_key}")
            
            return result
        return wrapper
    return decorator


# Fonction pour invalider le cache pour un tenant
def invalidate_cache(prefix: str, tenant_id: str, db: Optional[Session] = None):
    """
    Invalide le cache pour un type de données et un tenant spécifiques.
    
    Args:
        prefix: Préfixe pour le type de données
        tenant_id: ID du tenant
        db: Session de base de données (optionnelle)
    """
    pattern = f"{tenant_id}:{prefix}:*"
    CacheManager.delete_pattern(pattern)
    logger.info(f"Cache invalidé pour le modèle: {pattern}")


# Middleware de cache pour les requêtes GET
class CacheMiddleware:
    """
    Middleware pour mettre en cache les réponses des requêtes GET.
    """
    
    def __init__(self, app, ttl: int = 300):
        self.app = app
        self.ttl = ttl
        self.logger = logging.getLogger("communication-service.cache-middleware")
    
    async def __call__(self, request: Request, call_next):
        # Ne mettre en cache que les requêtes GET
        if request.method != "GET":
            return await call_next(request)
        
        # Extraire le tenant_id de l'en-tête ou du token
        tenant_id = request.headers.get("X-Tenant-ID")
        
        # Générer la clé de cache
        path = request.url.path
        query_string = str(request.url.query)
        cache_key = f"{tenant_id}:{path}:{query_string}" if tenant_id else f"{path}:{query_string}"
        cache_key = hashlib.md5(cache_key.encode()).hexdigest()
        
        # Essayer de récupérer depuis le cache
        cached_response = CacheManager.get(cache_key)
        if cached_response:
            self.logger.debug(f"Réponse récupérée depuis le cache: {cache_key}")
            return cached_response
        
        # Exécuter la requête
        response = await call_next(request)
        
        # Mettre en cache la réponse pour les requêtes réussies
        if 200 <= response.status_code < 300:
            # Attention: cette approche est simplifiée et peut ne pas fonctionner pour tous les types de réponses
            # Une implémentation plus robuste nécessiterait de gérer les StreamingResponse et autres types de réponse
            CacheManager.set(cache_key, response, self.ttl)
            self.logger.debug(f"Réponse mise en cache: {cache_key}")
        
        return response
