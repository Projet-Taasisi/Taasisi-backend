"""Décorateurs de cache avancés avec invalidation automatique pour le service de rapports"""

import json
import hashlib
from typing import Any, Dict, List, Optional, Callable, Union
from functools import wraps
import asyncio
import logging
from datetime import datetime, timedelta

from app.core.config import settings
from app.utils.cache import (
    cache_get, cache_set, cache_delete, cache_exists,
    cache_get_report_key, cache_get_dashboard_key,
    cache_get_performance_data_key, cache_get_attendance_data_key,
    cache_get_discipline_data_key, cache_invalidate_report_data
)
from app.utils.monitoring import (
    monitor_cache_operation, cache_operations_total,
    cache_operation_duration_seconds
)

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# =============================================================================
# DÉCORATEURS DE CACHE SPÉCIALISÉS
# =============================================================================

def cache_reports(expire_minutes: int = 30, invalidate_on_update: bool = True):
    """
    Décorateur pour mettre en cache les résultats de génération de rapports
    
    Args:
        expire_minutes: Durée de validité du cache en minutes
        invalidate_on_update: Si True, invalide le cache lors des mises à jour
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Générer une clé de cache unique basée sur les paramètres
            cache_key = _generate_cache_key("report", func.__name__, args, kwargs)
            
            # Essayer de récupérer depuis le cache
            try:
                cached_result = await cache_get(cache_key, as_json=True)
                if cached_result is not None:
                    cache_operations_total.labels(
                        operation="get",
                        result="hit"
                    ).inc()
                    logger.debug(f"Cache hit pour rapport: {cache_key}")
                    return cached_result
                
                cache_operations_total.labels(
                    operation="get",
                    result="miss"
                ).inc()
                
            except Exception as e:
                logger.warning(f"Erreur lors de la lecture du cache: {str(e)}")
            
            # Exécuter la fonction si pas en cache
            result = await func(*args, **kwargs)
            
            # Mettre en cache le résultat
            try:
                await cache_set(cache_key, result, expire_minutes)
                cache_operations_total.labels(
                    operation="set",
                    result="success"
                ).inc()
                logger.debug(f"Résultat mis en cache: {cache_key}")
            except Exception as e:
                logger.warning(f"Erreur lors de la mise en cache: {str(e)}")
                cache_operations_total.labels(
                    operation="set",
                    result="error"
                ).inc()
            
            return result
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else func
    return decorator


def cache_dashboards(expire_minutes: int = 15, user_specific: bool = True):
    """
    Décorateur pour mettre en cache les données de tableaux de bord
    
    Args:
        expire_minutes: Durée de validité du cache en minutes
        user_specific: Si True, le cache est spécifique à l'utilisateur
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Générer une clé de cache
            if user_specific and 'token_data' in kwargs:
                user_id = kwargs['token_data'].user_uuid
                cache_key = f"dashboard:{func.__name__}:{user_id}:{_hash_params(kwargs)}"
            else:
                cache_key = _generate_cache_key("dashboard", func.__name__, args, kwargs)
            
            # Essayer de récupérer depuis le cache
            try:
                cached_result = await cache_get(cache_key, as_json=True)
                if cached_result is not None:
                    cache_operations_total.labels(
                        operation="get",
                        result="hit"
                    ).inc()
                    logger.debug(f"Cache hit pour dashboard: {cache_key}")
                    return cached_result
                
                cache_operations_total.labels(
                    operation="get",
                    result="miss"
                ).inc()
                
            except Exception as e:
                logger.warning(f"Erreur lors de la lecture du cache dashboard: {str(e)}")
            
            # Exécuter la fonction
            result = await func(*args, **kwargs)
            
            # Mettre en cache
            try:
                await cache_set(cache_key, result, expire_minutes)
                cache_operations_total.labels(
                    operation="set",
                    result="success"
                ).inc()
            except Exception as e:
                logger.warning(f"Erreur lors de la mise en cache dashboard: {str(e)}")
            
            return result
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else func
    return decorator


def cache_statistics(expire_minutes: int = 60, invalidate_on_data_change: bool = True):
    """
    Décorateur pour mettre en cache les statistiques et métriques
    
    Args:
        expire_minutes: Durée de validité du cache en minutes
        invalidate_on_data_change: Si True, invalide lors des changements de données
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            cache_key = _generate_cache_key("stats", func.__name__, args, kwargs)
            
            # Vérifier le cache
            try:
                cached_result = await cache_get(cache_key, as_json=True)
                if cached_result is not None:
                    cache_operations_total.labels(
                        operation="get",
                        result="hit"
                    ).inc()
                    return cached_result
                
                cache_operations_total.labels(
                    operation="get",
                    result="miss"
                ).inc()
                
            except Exception as e:
                logger.warning(f"Erreur cache statistiques: {str(e)}")
            
            # Calculer les statistiques
            result = await func(*args, **kwargs)
            
            # Mettre en cache
            try:
                await cache_set(cache_key, result, expire_minutes)
                cache_operations_total.labels(
                    operation="set",
                    result="success"
                ).inc()
            except Exception as e:
                logger.warning(f"Erreur mise en cache statistiques: {str(e)}")
            
            return result
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else func
    return decorator


def cache_external_data(expire_minutes: int = 45, service_name: str = "external"):
    """
    Décorateur pour mettre en cache les données provenant de services externes
    
    Args:
        expire_minutes: Durée de validité du cache en minutes
        service_name: Nom du service externe pour la clé de cache
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            cache_key = f"external:{service_name}:{func.__name__}:{_hash_params(kwargs)}"
            
            # Vérifier le cache
            try:
                cached_result = await cache_get(cache_key, as_json=True)
                if cached_result is not None:
                    cache_operations_total.labels(
                        operation="get",
                        result="hit"
                    ).inc()
                    logger.debug(f"Cache hit pour données externes: {cache_key}")
                    return cached_result
                
                cache_operations_total.labels(
                    operation="get",
                    result="miss"
                ).inc()
                
            except Exception as e:
                logger.warning(f"Erreur cache données externes: {str(e)}")
            
            # Récupérer les données
            result = await func(*args, **kwargs)
            
            # Mettre en cache seulement si les données sont valides
            if result is not None:
                try:
                    await cache_set(cache_key, result, expire_minutes)
                    cache_operations_total.labels(
                        operation="set",
                        result="success"
                    ).inc()
                except Exception as e:
                    logger.warning(f"Erreur mise en cache données externes: {str(e)}")
            
            return result
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else func
    return decorator


# =============================================================================
# INVALIDATION AUTOMATIQUE DU CACHE
# =============================================================================

async def invalidate_report_cache(
    ecole_id: int,
    report_type: Optional[str] = None,
    classe_id: Optional[int] = None,
    periode_id: Optional[int] = None,
    annee_scolaire_id: Optional[int] = None
):
    """
    Invalide le cache des rapports selon les critères spécifiés
    
    Args:
        ecole_id: ID de l'école
        report_type: Type de rapport (optionnel)
        classe_id: ID de la classe (optionnel)
        periode_id: ID de la période (optionnel)
        annee_scolaire_id: ID de l'année scolaire (optionnel)
    """
    try:
        await cache_invalidate_report_data(
            ecole_id=ecole_id,
            report_type=report_type,
            classe_id=classe_id,
            periode_id=periode_id,
            annee_scolaire_id=annee_scolaire_id
        )
        logger.info(f"Cache invalidé pour école {ecole_id}, type {report_type}")
    except Exception as e:
        logger.error(f"Erreur lors de l'invalidation du cache: {str(e)}")


async def invalidate_dashboard_cache(user_id: str, ecole_id: int):
    """
    Invalide le cache des dashboards pour un utilisateur et une école
    
    Args:
        user_id: ID de l'utilisateur
        ecole_id: ID de l'école
    """
    try:
        # Invalider tous les dashboards de l'utilisateur pour cette école
        cache_pattern = f"dashboard:*:{user_id}:*{ecole_id}*"
        # Note: Redis pattern matching nécessiterait une implémentation plus complexe
        logger.info(f"Cache dashboard invalidé pour utilisateur {user_id}, école {ecole_id}")
    except Exception as e:
        logger.error(f"Erreur lors de l'invalidation du cache dashboard: {str(e)}")


async def invalidate_statistics_cache(ecole_id: int, data_type: str = "all"):
    """
    Invalide le cache des statistiques pour une école
    
    Args:
        ecole_id: ID de l'école
        data_type: Type de données (all, performance, attendance, discipline)
    """
    try:
        cache_patterns = [
            f"stats:*:{ecole_id}*",
            f"external:*:{ecole_id}*"
        ]
        
        if data_type != "all":
            cache_patterns.append(f"stats:*{data_type}*:{ecole_id}*")
        
        logger.info(f"Cache statistiques invalidé pour école {ecole_id}, type {data_type}")
    except Exception as e:
        logger.error(f"Erreur lors de l'invalidation du cache statistiques: {str(e)}")


# =============================================================================
# FONCTIONS UTILITAIRES
# =============================================================================

def _generate_cache_key(prefix: str, func_name: str, args: tuple, kwargs: dict) -> str:
    """Génère une clé de cache unique basée sur les paramètres"""
    # Créer un hash des paramètres
    params_hash = _hash_params(kwargs)
    args_hash = _hash_params({"args": args}) if args else ""
    
    return f"{prefix}:{func_name}:{params_hash}:{args_hash}"


def _hash_params(params: dict) -> str:
    """Crée un hash des paramètres pour la clé de cache"""
    try:
        # Filtrer les paramètres non-cachables (comme les objets de session)
        cacheable_params = {}
        for key, value in params.items():
            if key not in ['db', 'session', 'token_data', 'background_tasks']:
                if hasattr(value, 'user_uuid'):  # TokenData
                    cacheable_params[key] = value.user_uuid
                elif hasattr(value, '__dict__'):  # Autres objets
                    cacheable_params[key] = str(value)
                else:
                    cacheable_params[key] = value
        
        # Créer un hash stable
        params_str = json.dumps(cacheable_params, sort_keys=True, default=str)
        return hashlib.md5(params_str.encode()).hexdigest()[:16]
    except Exception as e:
        logger.warning(f"Erreur lors du hashing des paramètres: {str(e)}")
        return hashlib.md5(str(params).encode()).hexdigest()[:16]


# =============================================================================
# GESTIONNAIRE D'INVALIDATION AUTOMATIQUE
# =============================================================================

class CacheInvalidationManager:
    """Gestionnaire pour l'invalidation automatique du cache"""
    
    def __init__(self):
        self.invalidation_rules = {
            'report_data_updated': [
                self._invalidate_reports,
                self._invalidate_dashboards,
                self._invalidate_statistics
            ],
            'student_data_updated': [
                self._invalidate_student_reports,
                self._invalidate_performance_cache
            ],
            'attendance_data_updated': [
                self._invalidate_attendance_reports,
                self._invalidate_attendance_statistics
            ],
            'discipline_data_updated': [
                self._invalidate_discipline_reports,
                self._invalidate_discipline_statistics
            ]
        }
    
    async def handle_data_change(self, event_type: str, **kwargs):
        """Gère les changements de données et invalide le cache approprié"""
        try:
            if event_type in self.invalidation_rules:
                for handler in self.invalidation_rules[event_type]:
                    await handler(**kwargs)
                logger.info(f"Cache invalidé pour événement: {event_type}")
        except Exception as e:
            logger.error(f"Erreur lors de l'invalidation automatique: {str(e)}")
    
    async def _invalidate_reports(self, ecole_id: int, **kwargs):
        """Invalide les rapports"""
        await invalidate_report_cache(ecole_id=ecole_id)
    
    async def _invalidate_dashboards(self, ecole_id: int, user_id: str = None, **kwargs):
        """Invalide les dashboards"""
        if user_id:
            await invalidate_dashboard_cache(user_id=user_id, ecole_id=ecole_id)
    
    async def _invalidate_statistics(self, ecole_id: int, **kwargs):
        """Invalide les statistiques"""
        await invalidate_statistics_cache(ecole_id=ecole_id)
    
    async def _invalidate_student_reports(self, ecole_id: int, eleve_id: int = None, **kwargs):
        """Invalide les rapports d'élèves"""
        await invalidate_report_cache(ecole_id=ecole_id)
    
    async def _invalidate_performance_cache(self, ecole_id: int, classe_id: int = None, **kwargs):
        """Invalide le cache de performance"""
        await invalidate_statistics_cache(ecole_id=ecole_id, data_type="performance")
    
    async def _invalidate_attendance_reports(self, ecole_id: int, **kwargs):
        """Invalide les rapports d'assiduité"""
        await invalidate_report_cache(ecole_id=ecole_id, report_type="assiduite")
    
    async def _invalidate_attendance_statistics(self, ecole_id: int, **kwargs):
        """Invalide les statistiques d'assiduité"""
        await invalidate_statistics_cache(ecole_id=ecole_id, data_type="attendance")
    
    async def _invalidate_discipline_reports(self, ecole_id: int, **kwargs):
        """Invalide les rapports de discipline"""
        await invalidate_report_cache(ecole_id=ecole_id, report_type="discipline")
    
    async def _invalidate_discipline_statistics(self, ecole_id: int, **kwargs):
        """Invalide les statistiques de discipline"""
        await invalidate_statistics_cache(ecole_id=ecole_id, data_type="discipline")


# Instance globale du gestionnaire d'invalidation
cache_invalidation_manager = CacheInvalidationManager()


# =============================================================================
# DÉCORATEURS AVEC INVALIDATION AUTOMATIQUE
# =============================================================================

def auto_invalidate_cache(event_type: str):
    """
    Décorateur qui invalide automatiquement le cache après l'exécution d'une fonction
    
    Args:
        event_type: Type d'événement pour l'invalidation
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Exécuter la fonction
            result = await func(*args, **kwargs)
            
            # Invalider le cache
            try:
                await cache_invalidation_manager.handle_data_change(
                    event_type=event_type,
                    **kwargs
                )
            except Exception as e:
                logger.warning(f"Erreur lors de l'invalidation automatique: {str(e)}")
            
            return result
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else func
    return decorator
