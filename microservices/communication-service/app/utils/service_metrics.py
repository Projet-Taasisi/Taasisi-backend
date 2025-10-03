"""
Module pour mesurer les performances des services.
Complète le module metrics.py en fournissant des outils spécifiques aux services.
"""
import time
import logging
from typing import Dict, Any, Callable, Optional
from functools import wraps

logger = logging.getLogger(__name__)

# Dictionnaire pour stocker les métriques des services
service_metrics = {
    "operations": {},  # Métriques par opération
    "total_operations": 0,  # Nombre total d'opérations
    "total_errors": 0,  # Nombre total d'erreurs
}


def measure_execution_time(service_name: str, operation_name: str):
    """
    Décorateur pour mesurer le temps d'exécution d'une fonction.
    
    Args:
        service_name: Nom du service (ex: 'evenement', 'communication')
        operation_name: Nom de l'opération (ex: 'create', 'get', 'update')
    
    Returns:
        Callable: Décorateur
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Identifiant unique pour cette opération
            operation_id = f"{service_name}.{operation_name}"
            
            # Initialiser les métriques pour cette opération si nécessaire
            if operation_id not in service_metrics["operations"]:
                service_metrics["operations"][operation_id] = {
                    "count": 0,
                    "errors": 0,
                    "total_time": 0,
                    "min_time": float("inf"),
                    "max_time": 0,
                    "success_rate": 0,
                }
            
            # Incrémenter le compteur d'opérations total
            service_metrics["total_operations"] += 1
            
            # Mesurer le temps d'exécution
            start_time = time.time()
            
            try:
                # Exécuter la fonction
                result = await func(*args, **kwargs)
                
                # Calculer le temps d'exécution
                execution_time = time.time() - start_time
                
                # Mettre à jour les métriques
                service_metrics["operations"][operation_id]["count"] += 1
                service_metrics["operations"][operation_id]["total_time"] += execution_time
                service_metrics["operations"][operation_id]["min_time"] = min(
                    service_metrics["operations"][operation_id]["min_time"], execution_time
                )
                service_metrics["operations"][operation_id]["max_time"] = max(
                    service_metrics["operations"][operation_id]["max_time"], execution_time
                )
                
                # Calculer le taux de succès
                total = service_metrics["operations"][operation_id]["count"]
                errors = service_metrics["operations"][operation_id]["errors"]
                service_metrics["operations"][operation_id]["success_rate"] = (total - errors) / total if total > 0 else 0
                
                # Logger le temps d'exécution
                logger.info(f"Opération {operation_id} exécutée en {execution_time:.4f}s")
                
                return result
                
            except Exception as e:
                # En cas d'exception, incrémenter les compteurs d'erreurs
                execution_time = time.time() - start_time
                service_metrics["operations"][operation_id]["errors"] += 1
                service_metrics["total_errors"] += 1
                
                # Calculer le taux de succès
                total = service_metrics["operations"][operation_id]["count"]
                errors = service_metrics["operations"][operation_id]["errors"]
                service_metrics["operations"][operation_id]["success_rate"] = (total - errors) / total if total > 0 else 0
                
                logger.error(f"Erreur lors de l'opération {operation_id}: {str(e)}")
                raise
                
        return wrapper
    return decorator


def get_service_metrics() -> Dict[str, Any]:
    """
    Récupère toutes les métriques des services.
    
    Returns:
        Dict: Métriques collectées
    """
    result = {
        "total_operations": service_metrics["total_operations"],
        "total_errors": service_metrics["total_errors"],
        "error_rate": (service_metrics["total_errors"] / service_metrics["total_operations"]) 
                      if service_metrics["total_operations"] > 0 else 0,
        "operations": {}
    }
    
    # Calculer les statistiques pour chaque opération
    for operation_id, data in service_metrics["operations"].items():
        avg_time = data["total_time"] / data["count"] if data["count"] > 0 else 0
        
        result["operations"][operation_id] = {
            "count": data["count"],
            "errors": data["errors"],
            "success_rate": data["success_rate"],
            "avg_time": avg_time,
            "min_time": data["min_time"] if data["min_time"] != float("inf") else 0,
            "max_time": data["max_time"]
        }
    
    return result


def reset_service_metrics() -> None:
    """
    Réinitialise toutes les métriques des services.
    """
    service_metrics["total_operations"] = 0
    service_metrics["total_errors"] = 0
    service_metrics["operations"] = {}


def log_performance_data(service_name: str, operation_name: str, execution_time: float, success: bool = True) -> None:
    """
    Enregistre manuellement des données de performance pour une opération.
    Utile lorsque le décorateur ne peut pas être utilisé.
    
    Args:
        service_name: Nom du service
        operation_name: Nom de l'opération
        execution_time: Temps d'exécution en secondes
        success: Indique si l'opération a réussi
    """
    # Identifiant unique pour cette opération
    operation_id = f"{service_name}.{operation_name}"
    
    # Initialiser les métriques pour cette opération si nécessaire
    if operation_id not in service_metrics["operations"]:
        service_metrics["operations"][operation_id] = {
            "count": 0,
            "errors": 0,
            "total_time": 0,
            "min_time": float("inf"),
            "max_time": 0,
            "success_rate": 0,
        }
    
    # Incrémenter le compteur d'opérations total
    service_metrics["total_operations"] += 1
    
    # Mettre à jour les métriques
    service_metrics["operations"][operation_id]["count"] += 1
    service_metrics["operations"][operation_id]["total_time"] += execution_time
    service_metrics["operations"][operation_id]["min_time"] = min(
        service_metrics["operations"][operation_id]["min_time"], execution_time
    )
    service_metrics["operations"][operation_id]["max_time"] = max(
        service_metrics["operations"][operation_id]["max_time"], execution_time
    )
    
    # Si l'opération a échoué, incrémenter le compteur d'erreurs
    if not success:
        service_metrics["operations"][operation_id]["errors"] += 1
        service_metrics["total_errors"] += 1
    
    # Calculer le taux de succès
    total = service_metrics["operations"][operation_id]["count"]
    errors = service_metrics["operations"][operation_id]["errors"]
    service_metrics["operations"][operation_id]["success_rate"] = (total - errors) / total if total > 0 else 0
