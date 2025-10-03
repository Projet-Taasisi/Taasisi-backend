"""Router pour la gestion des tableaux de bord"""

from fastapi import APIRouter, Depends, Query, Path, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List, Optional, Dict, Any
from datetime import datetime
import logging

from app.db.database import get_db
from app.schemas.reports import DashboardConfig, DashboardItem
from app.core.security import (
    TokenData, get_token_data, allow_super_admin, 
    allow_admin_ecole, allow_prefet, allow_directeur_etudes
)
from app.utils.service_client import (
    user_service, student_service, grading_service,
    attendance_service, schedule_service
)
from app.utils.cache import cache_get, cache_set, cache_get_dashboard_key
from app.exceptions import NotFoundException, PermissionDeniedException
from app.core.config import settings

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)

# Router
router = APIRouter(prefix="/dashboards", tags=["Tableaux de bord"])


# Définition des tableaux de bord par défaut pour chaque rôle
default_dashboards = {
    "ROLE_SUPER_ADMIN": {
        "title": "Tableau de bord Super Administrateur",
        "description": "Vue globale des statistiques du système",
        "items": [
            {
                "id": "total_ecoles",
                "title": "Total des écoles",
                "type": "metric",
                "size": "small",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "ecoles_par_province",
                "title": "Distribution des écoles par province",
                "type": "chart",
                "chart_type": "pie",
                "size": "medium",
                "position": {"row": 0, "col": 1},
                "data": {}
            },
            {
                "id": "utilisateurs_par_role",
                "title": "Utilisateurs par rôle",
                "type": "chart",
                "chart_type": "bar",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "taux_reussite_global",
                "title": "Taux de réussite global",
                "type": "chart",
                "chart_type": "line",
                "size": "large",
                "position": {"row": 2, "col": 0},
                "data": {}
            }
        ]
    },
    "ROLE_ADMIN_ECOLE": {
        "title": "Tableau de bord Administrateur d'École",
        "description": "Vue d'ensemble de l'école",
        "items": [
            {
                "id": "total_eleves",
                "title": "Total des élèves",
                "type": "metric",
                "size": "small",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "total_enseignants",
                "title": "Total des enseignants",
                "type": "metric",
                "size": "small",
                "position": {"row": 0, "col": 1},
                "data": {}
            },
            {
                "id": "taux_reussite_ecole",
                "title": "Taux de réussite de l'école",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "absences_mensuel",
                "title": "Absences mensuelles",
                "type": "chart",
                "chart_type": "bar",
                "size": "medium",
                "position": {"row": 1, "col": 1},
                "data": {}
            },
            {
                "id": "finances_ecole",
                "title": "État financier",
                "type": "chart",
                "chart_type": "bar",
                "size": "large",
                "position": {"row": 2, "col": 0},
                "data": {}
            }
        ]
    },
    "ROLE_PREFET": {
        "title": "Tableau de bord Préfet",
        "description": "Supervision des activités académiques",
        "items": [
            {
                "id": "performance_classes",
                "title": "Performance des classes",
                "type": "chart",
                "chart_type": "bar",
                "size": "large",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "charge_enseignants",
                "title": "Charge de travail des enseignants",
                "type": "chart",
                "chart_type": "bar",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "incidents_discipline",
                "title": "Incidents disciplinaires",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 1},
                "data": {}
            },
            {
                "id": "tendances_annuelles",
                "title": "Tendances annuelles",
                "type": "chart",
                "chart_type": "line",
                "size": "large",
                "position": {"row": 2, "col": 0},
                "data": {}
            }
        ]
    },
    "ROLE_DIRECTEUR_ETUDES": {
        "title": "Tableau de bord Directeur des Études",
        "description": "Suivi académique et évaluation",
        "items": [
            {
                "id": "moyenne_par_classe",
                "title": "Moyenne par classe",
                "type": "chart",
                "chart_type": "bar",
                "size": "large",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "progression_periodes",
                "title": "Progression entre périodes",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "taux_reussite_matieres",
                "title": "Taux de réussite par matière",
                "type": "chart",
                "chart_type": "bar",
                "size": "medium",
                "position": {"row": 1, "col": 1},
                "data": {}
            },
            {
                "id": "eleves_difficulte",
                "title": "Élèves en difficulté",
                "type": "table",
                "size": "large",
                "position": {"row": 2, "col": 0},
                "data": {}
            }
        ]
    },
    "ROLE_DIRECTEUR_DISCIPLINE": {
        "title": "Tableau de bord Directeur de Discipline",
        "description": "Suivi de la discipline et des présences",
        "items": [
            {
                "id": "absences_quotidiennes",
                "title": "Absences quotidiennes",
                "type": "metric",
                "size": "small",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "retards_quotidiens",
                "title": "Retards quotidiens",
                "type": "metric",
                "size": "small",
                "position": {"row": 0, "col": 1},
                "data": {}
            },
            {
                "id": "tendance_absences",
                "title": "Tendance des absences",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "incidents_par_classe",
                "title": "Incidents par classe",
                "type": "chart",
                "chart_type": "bar",
                "size": "medium",
                "position": {"row": 1, "col": 1},
                "data": {}
            },
            {
                "id": "eleves_problematiques",
                "title": "Élèves problématiques",
                "type": "table",
                "size": "large",
                "position": {"row": 2, "col": 0},
                "data": {}
            }
        ]
    },
    "ROLE_TITULAIRE": {
        "title": "Tableau de bord Titulaire",
        "description": "Suivi de la classe",
        "items": [
            {
                "id": "performance_classe",
                "title": "Performance de la classe",
                "type": "chart",
                "chart_type": "bar",
                "size": "large",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "absences_classe",
                "title": "Absences de la classe",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "incidents_classe",
                "title": "Incidents de la classe",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 1},
                "data": {}
            },
            {
                "id": "top_eleves",
                "title": "Top 5 des élèves",
                "type": "table",
                "size": "medium",
                "position": {"row": 2, "col": 0},
                "data": {}
            },
            {
                "id": "eleves_difficulte_classe",
                "title": "Élèves en difficulté",
                "type": "table",
                "size": "medium",
                "position": {"row": 2, "col": 1},
                "data": {}
            }
        ]
    },
    "ROLE_ENSEIGNANT": {
        "title": "Tableau de bord Enseignant",
        "description": "Suivi des enseignements",
        "items": [
            {
                "id": "performances_cours",
                "title": "Performances par cours",
                "type": "chart",
                "chart_type": "bar",
                "size": "large",
                "position": {"row": 0, "col": 0},
                "data": {}
            },
            {
                "id": "comparaison_classes",
                "title": "Comparaison entre classes",
                "type": "chart",
                "chart_type": "bar",
                "size": "medium",
                "position": {"row": 1, "col": 0},
                "data": {}
            },
            {
                "id": "progression_eleves",
                "title": "Progression des élèves",
                "type": "chart",
                "chart_type": "line",
                "size": "medium",
                "position": {"row": 1, "col": 1},
                "data": {}
            },
            {
                "id": "prochaines_evaluations",
                "title": "Prochaines évaluations",
                "type": "table",
                "size": "large",
                "position": {"row": 2, "col": 0},
                "data": {}
            }
        ]
    }
}


@router.get("/default", response_model=DashboardConfig)
async def get_default_dashboard(
    token_data: TokenData = Depends(get_token_data)
):
    """Récupère le tableau de bord par défaut pour le rôle de l'utilisateur"""
    if not token_data:
        raise HTTPException(
            status_code=401,
            detail="Non authentifié",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    role = token_data.role
    user_id = int(token_data.sub)
    ecole_id = token_data.ecole_id or 0
    
    if role not in default_dashboards:
        raise NotFoundException(f"Aucun tableau de bord par défaut pour le rôle {role}")
    
    # Récupérer le dashboard par défaut pour ce rôle
    dashboard = default_dashboards[role].copy()
    
    # Ajouter les informations utilisateur
    dashboard["id"] = f"default:{role}:{ecole_id}"
    dashboard["user_id"] = user_id
    dashboard["role"] = role
    dashboard["ecole_id"] = ecole_id
    dashboard["is_default"] = True
    dashboard["created_at"] = datetime.utcnow()
    dashboard["updated_at"] = datetime.utcnow()
    
    # Charger les données pour chaque élément du tableau de bord
    await load_dashboard_data(dashboard, token_data)
    
    return dashboard


@router.get("/current", response_model=DashboardConfig)
async def get_current_dashboard(
    token_data: TokenData = Depends(get_token_data)
):
    """Récupère le tableau de bord actuel de l'utilisateur ou le tableau de bord par défaut si aucun n'est personnalisé"""
    # Pour l'instant, retourne simplement le tableau de bord par défaut
    # Dans une implémentation complète, cela vérifierait si l'utilisateur a un tableau de bord personnalisé
    return await get_default_dashboard(token_data)


@router.post("/refresh", response_model=DashboardConfig)
async def refresh_dashboard(
    token_data: TokenData = Depends(get_token_data)
):
    """Rafraîchit les données du tableau de bord actuel"""
    dashboard = await get_current_dashboard(token_data)
    
    # Forcer le rechargement des données
    await load_dashboard_data(dashboard, token_data, force_refresh=True)
    
    return dashboard


async def load_dashboard_data(dashboard: Dict[str, Any], token_data: TokenData, force_refresh: bool = False):
    """Charge les données pour chaque élément du tableau de bord"""
    role = token_data.role
    user_id = int(token_data.sub)
    ecole_id = token_data.ecole_id or 0
    
    # Vérifier si les données sont en cache
    if not force_refresh:
        cache_key = await cache_get_dashboard_key(user_id, role, ecole_id)
        cached_data = await cache_get(cache_key, as_json=True)
        if cached_data:
            # Mettre à jour les éléments avec les données en cache
            for item in dashboard["items"]:
                if item["id"] in cached_data:
                    item["data"] = cached_data[item["id"]]
            return
    
    # Si pas de cache ou force_refresh, charger les données pour chaque élément
    data = {}
    
    # Selon le rôle, charger différentes données
    try:
        # Pour simplifier, utilisons des données simulées pour tous les éléments
        import random
        from datetime import timedelta
        
        # Générer des données pour chaque élément
        for item in dashboard["items"]:
            item_id = item["id"]
            item_type = item["type"]
            chart_type = item.get("chart_type")
            
            if item_type == "metric":
                # Générer une métrique simple
                if "total" in item_id:
                    data[item_id] = {"value": random.randint(50, 1000), "unit": ""}
                elif "taux" in item_id:
                    data[item_id] = {"value": random.uniform(50, 100), "unit": "%"}
                else:
                    data[item_id] = {"value": random.randint(1, 100), "unit": ""}
                
                item["data"] = data[item_id]
            
            elif item_type == "chart":
                # Générer des données de graphique selon le type
                if chart_type in ["bar", "line"]:
                    labels = [f"Label {i}" for i in range(1, 8)]
                    values = [random.randint(10, 100) for _ in range(len(labels))]
                    
                    data[item_id] = {
                        "labels": labels,
                        "datasets": [{
                            "label": "Données",
                            "data": values
                        }]
                    }
                
                elif chart_type == "pie":
                    labels = [f"Catégorie {i}" for i in range(1, 6)]
                    values = [random.randint(10, 100) for _ in range(len(labels))]
                    
                    data[item_id] = {
                        "labels": labels,
                        "datasets": [{
                            "data": values
                        }]
                    }
                
                item["data"] = data[item_id]
            
            elif item_type == "table":
                # Générer des données de tableau
                headers = ["Colonne 1", "Colonne 2", "Colonne 3", "Colonne 4"]
                rows = [
                    [f"Valeur {i}-{j}" for j in range(len(headers))]
                    for i in range(5)
                ]
                
                data[item_id] = {
                    "headers": headers,
                    "rows": rows
                }
                
                item["data"] = data[item_id]
        
        # Mettre en cache les données pour une utilisation future
        cache_key = await cache_get_dashboard_key(user_id, role, ecole_id)
        await cache_set(cache_key, data)
    
    except Exception as e:
        logger.error(f"Error loading dashboard data: {str(e)}")
        # En cas d'erreur, laisser les données vides
        for item in dashboard["items"]:
            item["data"] = {"error": "Impossible de charger les données"}
