"""Utilitaire de cache Redis pour le service de rapports"""

import json
from typing import Any, Dict, List, Optional, Union
import redis.asyncio as redis
import logging
from datetime import timedelta

from app.core.config import settings
from app.exceptions import CacheException

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# Client Redis
redis_client = None


async def get_redis_client() -> redis.Redis:
    """Récupère ou initialise le client Redis"""
    global redis_client
    if redis_client is None:
        try:
            redis_client = redis.from_url(
                settings.REDIS_URL, encoding="utf-8", decode_responses=True
            )
            # Vérifier la connexion
            await redis_client.ping()
            logger.info("Redis connection established successfully")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {str(e)}")
            raise CacheException(f"Redis connection error: {str(e)}")
    return redis_client


async def close_redis_client():
    """Ferme la connexion Redis"""
    global redis_client
    if redis_client is not None:
        await redis_client.close()
        redis_client = None
        logger.info("Redis connection closed")


async def cache_set(key: str, value: Any, expiry_minutes: Optional[int] = None) -> bool:
    """Stocke une valeur dans le cache Redis"""
    try:
        client = await get_redis_client()

        # Conversion en JSON pour les objets complexes
        if not isinstance(value, (str, int, float, bool)):
            value = json.dumps(value)

        # Définir l'expiration si spécifiée, sinon utiliser la valeur par défaut
        expiry = expiry_minutes or settings.REPORT_CACHE_EXPIRY

        await client.set(key, value, ex=timedelta(minutes=expiry))
        return True
    except Exception as e:
        logger.error(f"Redis set error for key '{key}': {str(e)}")
        return False


async def cache_get(key: str, as_json: bool = False) -> Optional[Union[str, Dict[str, Any]]]:
    """Récupère une valeur du cache Redis"""
    try:
        client = await get_redis_client()
        value = await client.get(key)

        if value is None:
            return None

        if as_json:
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                logger.warning(f"Failed to decode JSON for key '{key}'")
                return value

        return value
    except Exception as e:
        logger.error(f"Redis get error for key '{key}': {str(e)}")
        return None


async def cache_delete(key: str) -> bool:
    """Supprime une valeur du cache Redis"""
    try:
        client = await get_redis_client()
        await client.delete(key)
        return True
    except Exception as e:
        logger.error(f"Redis delete error for key '{key}': {str(e)}")
        return False


async def cache_exists(key: str) -> bool:
    """Vérifie si une clé existe dans le cache Redis"""
    try:
        client = await get_redis_client()
        return bool(await client.exists(key))
    except Exception as e:
        logger.error(f"Redis exists error for key '{key}': {str(e)}")
        return False


async def cache_get_report_key(report_id: int, version: Optional[str] = None) -> str:
    """Génère une clé de cache pour un rapport"""
    if version:
        return f"report:{report_id}:v{version}"
    return f"report:{report_id}"


async def cache_get_dashboard_key(user_id: int, role: str, ecole_id: int) -> str:
    """Génère une clé de cache pour un tableau de bord"""
    return f"dashboard:{user_id}:{role}:{ecole_id}"


# Clés pour données fréquemment utilisées
async def cache_get_performance_data_key(classe_id: int, periode_id: int) -> str:
    """Génère une clé de cache pour les données de performance"""
    return f"performance_data:{classe_id}:{periode_id}"


async def cache_get_attendance_data_key(
    ecole_id: int, 
    periode_id: int, 
    date_debut: Optional[str] = None, 
    date_fin: Optional[str] = None
) -> str:
    """Génère une clé de cache pour les données d'assiduité"""
    if date_debut and date_fin:
        return f"attendance_data:{ecole_id}:{periode_id}:{date_debut}:{date_fin}"
    return f"attendance_data:{ecole_id}:{periode_id}"


async def cache_get_discipline_data_key(
    ecole_id: int, 
    periode_id: Optional[int] = None, 
    date_debut: Optional[str] = None, 
    date_fin: Optional[str] = None
) -> str:
    """Génère une clé de cache pour les données de discipline"""
    base_key = f"discipline_data:{ecole_id}"
    if periode_id:
        base_key += f":{periode_id}"
    if date_debut and date_fin:
        base_key += f":{date_debut}:{date_fin}"
    return base_key


async def cache_get_teacher_workload_key(
    ecole_id: int, 
    enseignant_id: Optional[int] = None, 
    periode_id: Optional[int] = None
) -> str:
    """Génère une clé de cache pour les données de charge de travail des enseignants"""
    base_key = f"teacher_workload:{ecole_id}"
    if enseignant_id:
        base_key += f":{enseignant_id}"
    if periode_id:
        base_key += f":{periode_id}"
    return base_key


async def cache_get_financial_data_key(ecole_id: int, annee_scolaire_id: int, periode_id: Optional[int] = None) -> str:
    """Génère une clé de cache pour les données financières"""
    base_key = f"financial_data:{ecole_id}:{annee_scolaire_id}"
    if periode_id:
        base_key += f":{periode_id}"
    return base_key


async def cache_get_user_data_key(user_id: int) -> str:
    """Génère une clé de cache pour les données utilisateur"""
    return f"user_data:{user_id}"


async def cache_get_student_data_key(eleve_id: int) -> str:
    """Génère une clé de cache pour les données d'un élève"""
    return f"student_data:{eleve_id}"


async def cache_get_class_data_key(classe_id: int) -> str:
    """Génère une clé de cache pour les données d'une classe"""
    return f"class_data:{classe_id}"


async def cache_get_tendances_annuelles_key(ecole_id: int, annee_scolaire_id: int, include_attendance: bool = False, include_discipline: bool = False) -> str:
    """Génère une clé de cache pour les données de tendances annuelles"""
    return f"tendances_annuelles:{ecole_id}:{annee_scolaire_id}:{include_attendance}:{include_discipline}"


async def cache_bulk_set(key_value_pairs: Dict[str, Any], expiry_minutes: Optional[int] = None) -> bool:
    """
    Stocke plusieurs paires clé-valeur dans le cache Redis en une seule opération.
    Utile pour réduire les allers-retours réseau lors du stockage de données volumineuses.
    
    Args:
        key_value_pairs: Dictionnaire contenant les paires clé-valeur à stocker
        expiry_minutes: Durée de validité en minutes (optionnel)
    
    Returns:
        bool: True si l'opération a réussi, False sinon
    """
    try:
        client = await get_redis_client()
        pipe = client.pipeline()

        # Définir l'expiration si spécifiée, sinon utiliser la valeur par défaut
        expiry = expiry_minutes or settings.REPORT_CACHE_EXPIRY
        exp_seconds = int(timedelta(minutes=expiry).total_seconds())

        for key, value in key_value_pairs.items():
            # Conversion en JSON pour les objets complexes
            if not isinstance(value, (str, int, float, bool)):
                value = json.dumps(value)
    
            pipe.set(key, value, ex=exp_seconds)

        await pipe.execute()
        return True
    except Exception as e:
        logger.error(f"Redis bulk set error: {str(e)}")
        return False


async def cache_get_multiple(keys: List[str], as_json: bool = False) -> Dict[str, Any]:
    """
    Récupère plusieurs valeurs du cache Redis en une seule opération.
    
    Args:
        keys: Liste des clés à récupérer
        as_json: Si True, tente de décoder les valeurs comme du JSON
    
    Returns:
        Dict[str, Any]: Dictionnaire contenant les paires clé-valeur trouvées
    """
    try:
        client = await get_redis_client()
        values = await client.mget(keys)

        result = {}
        for i, key in enumerate(keys):
            if values[i] is not None:
                value = values[i]
                if as_json and value:
                    try:
                        value = json.loads(value)
                    except json.JSONDecodeError:
                        logger.warning(f"Failed to decode JSON for key '{key}'")
                result[key] = value

        return result
    except Exception as e:
        logger.error(f"Redis mget error: {str(e)}")
        return {}


async def cache_invalidate_report_data(
    ecole_id: int, 
    report_type: Optional[str] = None, 
    classe_id: Optional[int] = None, 
    periode_id: Optional[int] = None,
    annee_scolaire_id: Optional[int] = None
) -> bool:
    """
    Invalide les données de cache liées à un type de rapport spécifique.
    Utile lors de la mise à jour de données qui affectent plusieurs rapports.
    
    Args:
        ecole_id: ID de l'école concernée
        report_type: Type de rapport (optionnel)
        classe_id: ID de la classe (optionnel)
        periode_id: ID de la période (optionnel)
        annee_scolaire_id: ID de l'année scolaire (optionnel)

    Returns:
        bool: True si l'opération a réussi, False sinon
    """
    try:
        client = await get_redis_client()
        # Création du pattern pour la suppression
        pattern = f"*{ecole_id}*"
        if report_type:
            pattern = f"*{report_type}*{ecole_id}*"
        if classe_id:
            pattern += f"*{classe_id}*"
        if periode_id:
            pattern += f"*{periode_id}*"
        if annee_scolaire_id:
            pattern += f"*{annee_scolaire_id}*"

        # Récupérer toutes les clés correspondant au pattern
        keys = await client.keys(pattern)
        if keys:
            # Supprimer toutes les clés trouvées
            deleted = await client.delete(*keys)
            logger.info(f"Cache invalidation: {deleted} keys removed matching pattern '{pattern}'")
        return True
    except Exception as e:
        logger.error(f"Error invalidating cache for report data: {str(e)}")
        return False
