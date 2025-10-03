"""
Endpoints pour la gestion et la consultation des métriques de l'API.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from typing import Dict, Any

from app.utils.metrics import get_metrics, reset_metrics
from app.api.deps import admin_only

router = APIRouter()


@router.get("/", response_model=Dict[str, Any])
async def read_metrics(token: Dict[str, Any] = Depends(admin_only)):
    """
    Récupère les métriques de performance de l'API.
    
    Cette route retourne des statistiques détaillées sur les performances des endpoints.
    Nécessite le rôle d'administrateur.
    
    Informations retournées:
    - Nombre total de requêtes
    - Nombre total d'erreurs
    - Taux d'erreur global
    - Métriques par endpoint:
      - Nombre d'appels
      - Nombre d'erreurs
      - Taux d'erreur
      - Temps de réponse moyen, minimum et maximum
    
    Exemple de réponse:
    ```json
    {
        "total_requests": 1250,
        "total_errors": 12,
        "error_rate": 0.0096,
        "endpoints": {
            "GET /api/evenements/": {
                "count": 450,
                "errors": 2,
                "error_rate": 0.0044,
                "avg_time": 0.0156,
                "min_time": 0.0021,
                "max_time": 0.1523
            },
            "GET /api/evenements/{evenement_id}": {
                "count": 300,
                "errors": 5,
                "error_rate": 0.0167,
                "avg_time": 0.0234,
                "min_time": 0.0043,
                "max_time": 0.2154
            }
        }
    }
    ```
    """
    return get_metrics()


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_metrics_endpoint(token: Dict[str, Any] = Depends(admin_only)):
    """
    Réinitialise toutes les métriques collectées.
    
    Cette route permet de remettre à zéro toutes les statistiques de performance.
    Nécessite le rôle d'administrateur.
    
    La réinitialisation est utile pour commencer une nouvelle session de mesure
    ou après avoir résolu des problèmes de performance.
    """
    reset_metrics()
    return None
