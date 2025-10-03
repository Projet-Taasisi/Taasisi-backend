"""
Monitoring et métriques pour le service d'authentification.

Ce module fournit:
- Des décorateurs pour mesurer le temps d'exécution des fonctions
- Des utilitaires pour enregistrer des métriques de performance
- Des fonctions pour tracer les performances des opérations
"""

import functools
import logging
import time
from typing import Any, Callable, Optional, TypeVar, cast

from app.core.config import settings

logger = logging.getLogger(__name__)

# Type générique pour les fonctions décorées
F = TypeVar("F", bound=Callable[..., Any])


def measure_execution_time(
    operation_name: Optional[str] = None,
    log_level: str = "DEBUG",
    tenant_id_arg: Optional[str] = None,
) -> Callable[[F], F]:
    """
    Décorateur pour mesurer le temps d'exécution d'une fonction.

    Args:
        operation_name (Optional[str]): Nom de l'opération pour le logging
        log_level (str): Niveau de log à utiliser (DEBUG, INFO, etc.)
        tenant_id_arg (Optional[str]): Nom de l'argument qui contient l'ID du tenant

    Returns:
        Callable: Décorateur configuré
    """

    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            # Déterminer le nom de l'opération
            op_name = operation_name or func.__name__

            # Extraire l'ID du tenant des arguments si spécifié
            tenant_id = None
            if tenant_id_arg and tenant_id_arg in kwargs:
                tenant_id = kwargs[tenant_id_arg]

            # Mesurer le temps d'exécution
            start_time = time.time()
            try:
                # Exécuter la fonction
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                # Capturer l'erreur et la durée en cas d'exception
                duration = time.time() - start_time

                # Journaliser l'erreur avec les métadonnées pertinentes
                log_context = {
                    "operation": op_name,
                    "duration": duration,
                    "error": str(e),
                    "exception_type": type(e).__name__,
                }

                if tenant_id:
                    log_context["tenant_id"] = tenant_id

                logger.error(
                    f"Error in {op_name}: {str(e)} (took {duration:.4f}s)",
                    extra=log_context,
                )
                # Re-lever l'exception pour qu'elle soit gérée en amont
                raise
            finally:
                # Calculer la durée totale
                duration = time.time() - start_time

                # Déterminer le niveau de log à utiliser
                log_func = getattr(logger, log_level.lower())

                # Préparer le contexte du log
                log_context = {"operation": op_name, "duration": duration}

                if tenant_id:
                    log_context["tenant_id"] = tenant_id

                # Logger la durée
                log_func(f"{op_name} completed in {duration:.4f}s", extra=log_context)

                # Journaliser si l'opération est lente (plus de 1 seconde)
                if duration > 1.0 and log_level.lower() == "debug":
                    logger.warning(
                        f"Slow operation: {op_name} took {duration:.4f}s",
                        extra=log_context,
                    )

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            # Même logique que async_wrapper mais pour fonctions synchrones
            op_name = operation_name or func.__name__

            tenant_id = None
            if tenant_id_arg and tenant_id_arg in kwargs:
                tenant_id = kwargs[tenant_id_arg]

            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                duration = time.time() - start_time

                log_context = {
                    "operation": op_name,
                    "duration": duration,
                    "error": str(e),
                    "exception_type": type(e).__name__,
                }

                if tenant_id:
                    log_context["tenant_id"] = tenant_id

                logger.error(
                    f"Error in {op_name}: {str(e)} (took {duration:.4f}s)",
                    extra=log_context,
                )
                raise
            finally:
                duration = time.time() - start_time

                log_func = getattr(logger, log_level.lower())

                log_context = {"operation": op_name, "duration": duration}

                if tenant_id:
                    log_context["tenant_id"] = tenant_id

                log_func(f"{op_name} completed in {duration:.4f}s", extra=log_context)

                if duration > 1.0 and log_level.lower() == "debug":
                    logger.warning(
                        f"Slow operation: {op_name} took {duration:.4f}s",
                        extra=log_context,
                    )

        # Déterminer s'il s'agit d'une fonction asynchrone ou synchrone
        if asyncio_is_installed() and is_async_callable(func):
            return cast(F, async_wrapper)
        else:
            return cast(F, sync_wrapper)

    return decorator


def setup_prometheus_metrics(app):
    """
    Configure les métriques Prometheus pour FastAPI.

    Args:
        app: L'application FastAPI
    """
    if settings.ENABLE_METRICS:
        try:
            from prometheus_fastapi_instrumentator import Instrumentator

            instrumentator = Instrumentator().instrument(app)

            # Ajouter des métriques supplémentaires si nécessaire
            instrumentator.expose(app, endpoint=settings.METRICS_PATH)

            logger.info(f"Prometheus metrics enabled at {settings.METRICS_PATH}")
        except ImportError:
            logger.warning(
                "prometheus_fastapi_instrumentator not installed, metrics are disabled"
            )
        except Exception as e:
            logger.error(f"Failed to setup metrics: {str(e)}")


def asyncio_is_installed() -> bool:
    """
    Vérifie si asyncio est disponible.

    Returns:
        bool: True si asyncio est disponible
    """
    try:
        # This is a simplified check. A more robust check might involve
        # trying to get the running loop.
        import asyncio

        return asyncio.get_event_loop() is not None
    except (ImportError, RuntimeError):
        return False


def is_async_callable(obj: Callable) -> bool:
    """
    Vérifie si un callable est asynchrone.

    Args:
        obj (Callable): Objet à vérifier

    Returns:
        bool: True si l'objet est un callable asynchrone
    """
    try:
        import asyncio
        import inspect

        return asyncio.iscoroutinefunction(obj) or inspect.isawaitable(obj)
    except ImportError:
        return False
