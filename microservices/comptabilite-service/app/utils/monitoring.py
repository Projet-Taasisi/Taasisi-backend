"""
Système de monitoring et métriques pour le service de comptabilité
"""
import time
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from functools import wraps
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

# Configuration du logger
logger = logging.getLogger("comptabilite-service.monitoring")

# Métriques Prometheus
# Compteurs pour les opérations
factures_created_total = Counter(
    'comptabilite_factures_created_total',
    'Nombre total de factures créées',
    ['tenant_id', 'classe_id']
)

paiements_created_total = Counter(
    'comptabilite_paiements_created_total',
    'Nombre total de paiements créés',
    ['tenant_id', 'methode_paiement']
)

# Métriques de montants financiers
montant_factures_total = Counter(
    'comptabilite_montant_factures_total',
    'Montant total des factures émises',
    ['tenant_id', 'devise']
)

montant_paiements_total = Counter(
    'comptabilite_montant_paiements_total',
    'Montant total des paiements reçus',
    ['tenant_id', 'methode_paiement']
)

# Jauges pour les statuts
factures_en_attente = Gauge(
    'comptabilite_factures_en_attente',
    'Nombre de factures en attente de paiement',
    ['tenant_id']
)

factures_partielles = Gauge(
    'comptabilite_factures_partielles',
    'Nombre de factures partiellement payées',
    ['tenant_id']
)

# Histogrammes pour les temps de réponse
request_duration = Histogram(
    'comptabilite_request_duration_seconds',
    'Durée des requêtes HTTP',
    ['method', 'endpoint', 'status_code']
)

# Métriques de détection de fraude
fraud_detections_total = Counter(
    'comptabilite_fraud_detections_total',
    'Nombre de détections de fraude',
    ['tenant_id', 'type_fraude']
)

# Métriques d'erreurs
errors_total = Counter(
    'comptabilite_errors_total',
    'Nombre total d\'erreurs',
    ['tenant_id', 'error_type', 'endpoint']
)

# Métriques de cache
cache_hits_total = Counter(
    'comptabilite_cache_hits_total',
    'Nombre de hits cache',
    ['tenant_id', 'cache_type']
)

cache_misses_total = Counter(
    'comptabilite_cache_misses_total',
    'Nombre de miss cache',
    ['tenant_id', 'cache_type']
)

class PrometheusMiddleware(BaseHTTPMiddleware):
    """
    Middleware pour collecter automatiquement les métriques des requêtes HTTP
    """
    
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        # Extraire des informations de la requête
        method = request.method
        path = request.url.path
        tenant_id = request.headers.get('X-Tenant-ID', 'unknown')
        
        try:
            response = await call_next(request)
            status_code = response.status_code
            
            # Enregistrer la durée de la requête
            duration = time.time() - start_time
            request_duration.labels(
                method=method,
                endpoint=path,
                status_code=status_code
            ).observe(duration)
            
            return response
            
        except Exception as e:
            # Enregistrer les erreurs
            duration = time.time() - start_time
            request_duration.labels(
                method=method,
                endpoint=path,
                status_code=500
            ).observe(duration)
            
            errors_total.labels(
                tenant_id=tenant_id,
                error_type=type(e).__name__,
                endpoint=path
            ).inc()
            
            logger.error(f"Erreur dans {method} {path}: {str(e)}")
            raise

def track_facture_creation(tenant_id: str, classe_id: int, montant: float, devise: str = "CDF"):
    """
    Enregistre la création d'une facture dans les métriques
    """
    factures_created_total.labels(
        tenant_id=tenant_id,
        classe_id=str(classe_id)
    ).inc()
    
    montant_factures_total.labels(
        tenant_id=tenant_id,
        devise=devise
    ).inc(montant)

def track_paiement_creation(tenant_id: str, methode_paiement: str, montant: float):
    """
    Enregistre la création d'un paiement dans les métriques
    """
    paiements_created_total.labels(
        tenant_id=tenant_id,
        methode_paiement=methode_paiement
    ).inc()
    
    montant_paiements_total.labels(
        tenant_id=tenant_id,
        methode_paiement=methode_paiement
    ).inc(montant)

def track_fraud_detection(tenant_id: str, type_fraude: str):
    """
    Enregistre une détection de fraude
    """
    fraud_detections_total.labels(
        tenant_id=tenant_id,
        type_fraude=type_fraude
    ).inc()
    
    logger.warning(f"Détection de fraude: {type_fraude} pour tenant {tenant_id}")

def track_cache_hit(tenant_id: str, cache_type: str):
    """
    Enregistre un hit cache
    """
    cache_hits_total.labels(
        tenant_id=tenant_id,
        cache_type=cache_type
    ).inc()

def track_cache_miss(tenant_id: str, cache_type: str):
    """
    Enregistre un miss cache
    """
    cache_misses_total.labels(
        tenant_id=tenant_id,
        cache_type=cache_type
    ).inc()

def update_factures_gauges(tenant_id: str, en_attente: int, partielles: int):
    """
    Met à jour les jauges des statuts de factures
    """
    factures_en_attente.labels(tenant_id=tenant_id).set(en_attente)
    factures_partielles.labels(tenant_id=tenant_id).set(partielles)

async def get_business_metrics(tenant_id: str) -> Dict[str, Any]:
    """
    Récupère les métriques métier pour un tenant
    """
    try:
        # Ces métriques seraient calculées depuis la base de données
        # Pour l'exemple, on retourne des valeurs par défaut
        return {
            "factures_total": 0,
            "factures_en_attente": 0,
            "factures_payees": 0,
            "montant_total_factures": 0.0,
            "montant_total_paiements": 0.0,
            "taux_recouvrement": 0.0,
            "nombre_eleves_en_regle": 0,
            "nombre_eleves_en_retard": 0,
            "derniere_mise_a_jour": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Erreur récupération métriques métier: {e}")
        return {}

def monitoring_decorator(metric_name: str):
    """
    Décorateur pour surveiller automatiquement les fonctions
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            
            try:
                result = await func(*args, **kwargs)
                
                # Enregistrer le succès
                duration = time.time() - start_time
                logger.info(f"{metric_name} exécuté avec succès en {duration:.3f}s")
                
                return result
                
            except Exception as e:
                # Enregistrer l'erreur
                duration = time.time() - start_time
                logger.error(f"Erreur dans {metric_name} après {duration:.3f}s: {e}")
                raise
                
        return wrapper
    return decorator

def get_prometheus_metrics() -> str:
    """
    Génère les métriques au format Prometheus
    """
    return generate_latest()

def get_metrics_content_type() -> str:
    """
    Retourne le content-type pour les métriques Prometheus
    """
    return CONTENT_TYPE_LATEST
