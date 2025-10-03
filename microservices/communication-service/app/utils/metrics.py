"""
Module pour la gestion des métriques de l'API.
Permet de suivre les performances des endpoints et de générer des statistiques.
"""
import time
from typing import Dict, List, Tuple, Any, Optional
import logging
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

# Dictionnaire pour stocker les métriques
metrics_data = {
    "endpoints": {},  # Métriques par endpoint
    "total_requests": 0,  # Nombre total de requêtes
    "total_errors": 0,  # Nombre total d'erreurs
}


class MetricsMiddleware(BaseHTTPMiddleware):
    """
    Middleware pour collecter des métriques sur les requêtes HTTP.
    Mesure le temps de réponse, compte les requêtes et les erreurs.
    """
    
    async def dispatch(self, request: Request, call_next):
        """
        Intercepte chaque requête pour mesurer le temps de réponse et collecter des métriques.
        
        Args:
            request: Requête HTTP entrante
            call_next: Fonction pour continuer le traitement de la requête
            
        Returns:
            Response: Réponse HTTP
        """
        # Temps de début de la requête
        start_time = time.time()
        
        # Identifier l'endpoint
        path = request.url.path
        method = request.method
        endpoint = f"{method} {path}"
        
        # Initialiser les métriques pour cet endpoint si nécessaire
        if endpoint not in metrics_data["endpoints"]:
            metrics_data["endpoints"][endpoint] = {
                "count": 0,
                "errors": 0,
                "total_time": 0,
                "min_time": float("inf"),
                "max_time": 0,
            }
        
        # Incrémenter le compteur de requêtes total
        metrics_data["total_requests"] += 1
        
        try:
            # Exécuter la requête
            response = await call_next(request)
            
            # Calculer le temps de réponse
            process_time = time.time() - start_time
            
            # Mettre à jour les métriques
            metrics_data["endpoints"][endpoint]["count"] += 1
            metrics_data["endpoints"][endpoint]["total_time"] += process_time
            metrics_data["endpoints"][endpoint]["min_time"] = min(
                metrics_data["endpoints"][endpoint]["min_time"], process_time
            )
            metrics_data["endpoints"][endpoint]["max_time"] = max(
                metrics_data["endpoints"][endpoint]["max_time"], process_time
            )
            
            # Si c'est une erreur (code >= 400), incrémenter le compteur d'erreurs
            if response.status_code >= 400:
                metrics_data["endpoints"][endpoint]["errors"] += 1
                metrics_data["total_errors"] += 1
            
            # Ajouter l'en-tête X-Process-Time à la réponse
            response.headers["X-Process-Time"] = str(process_time)
            
            return response
            
        except Exception as e:
            # En cas d'exception, incrémenter les compteurs d'erreurs
            process_time = time.time() - start_time
            metrics_data["endpoints"][endpoint]["errors"] += 1
            metrics_data["total_errors"] += 1
            logger.error(f"Erreur lors du traitement de la requête {endpoint}: {str(e)}")
            raise


def get_metrics() -> Dict[str, Any]:
    """
    Récupère toutes les métriques collectées.
    
    Returns:
        Dict: Métriques collectées
    """
    # Calculer les moyennes pour chaque endpoint
    result = {
        "total_requests": metrics_data["total_requests"],
        "total_errors": metrics_data["total_errors"],
        "error_rate": (metrics_data["total_errors"] / metrics_data["total_requests"]) 
                      if metrics_data["total_requests"] > 0 else 0,
        "endpoints": {}
    }
    
    # Calculer les statistiques pour chaque endpoint
    for endpoint, data in metrics_data["endpoints"].items():
        avg_time = data["total_time"] / data["count"] if data["count"] > 0 else 0
        error_rate = data["errors"] / data["count"] if data["count"] > 0 else 0
        
        result["endpoints"][endpoint] = {
            "count": data["count"],
            "errors": data["errors"],
            "error_rate": error_rate,
            "avg_time": avg_time,
            "min_time": data["min_time"] if data["min_time"] != float("inf") else 0,
            "max_time": data["max_time"]
        }
    
    return result


def reset_metrics() -> None:
    """
    Réinitialise toutes les métriques.
    """
    metrics_data["total_requests"] = 0
    metrics_data["total_errors"] = 0
    metrics_data["endpoints"] = {}
