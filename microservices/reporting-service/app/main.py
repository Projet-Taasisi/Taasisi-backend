"""Point d'entru00e9e principal du service de rapports"""

from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging
from logging.config import dictConfig
import asyncio
from datetime import datetime

from app.core.config import settings
from app.db.database import init_db
from app.routers import reports, security_monitoring, dashboards
from app.api import monitoring
from app.exceptions import (
    NotFoundException,
    ConflictException,
    ValidationException,
    PermissionDeniedException,
    DatabaseException,
    ServiceUnavailableException,
    ReportGenerationException,
    CacheException,
    not_found_exception_handler,
    conflict_exception_handler,
    validation_exception_handler,
    permission_denied_exception_handler,
    database_exception_handler,
    service_unavailable_exception_handler,
    report_generation_exception_handler,
    cache_exception_handler,
)
from app.utils.service_client import close_service_clients
from app.utils.cache import close_redis_client
from app.utils.monitoring import (
    init_service_info,
    update_active_connections,
    monitor_endpoint,
    http_requests_total,
    http_request_duration_seconds,
)
from app.middleware.security import (
    ReportingSecurityMiddleware,
    TenantIsolationMiddleware,
)
import time

# Configuration du logging
log_config = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": settings.LOG_LEVEL,
            "formatter": "default",
        },
        "file": {
            "class": "logging.FileHandler",
            "filename": "reporting.log",
            "level": settings.LOG_LEVEL,
            "formatter": "default",
        },
    },
    "loggers": {
        settings.SERVICE_NAME: {
            "handlers": ["console", "file"],
            "level": settings.LOG_LEVEL,
        },
    },
}

dictConfig(log_config)
logger = logging.getLogger(settings.SERVICE_NAME)

# Création de l'application FastAPI avec documentation avancée
app = FastAPI(
    title=f"API de Rapports et Statistiques pour Écoles Secondaires",
    description="""Ce service fournit des rapports et tableaux de bord statistiques pour les écoles secondaires en RDC.
    
Les différents acteurs du système éducatif (préfet, directeur des études, directeur de discipline, etc.) peuvent accéder à
des rapports adaptés à leurs besoins et responsabilités, conformément à la hiérarchie scolaire établie.

## Fonctionnalités principales

* **Génération de rapports** - Création de différents types de rapports analytiques
* **Tableaux de bord personnalisés** - Visualisations adaptées à chaque rôle
* **Planification de rapports** - Génération automatique périodique
* **Export multiformat** - PDF, Excel, CSV, et graphiques

## Types de rapports disponibles

* Performance par classe
* Progression des élèves
* Assiduité (présences et absences)
* Discipline
* Charge de travail des enseignants
* Comparaison entre périodes
* Tendances annuelles
* État financier

## Autorisations

L'accès aux rapports est contrôlé en fonction du rôle de l'utilisateur dans la hiérarchie scolaire.

## Informations techniques

Ce service s'intègre avec d'autres microservices pour obtenir les données nécessaires à la génération des rapports.
    """,
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {
            "name": "Rapports",
            "description": "Endpoints pour la gestion des rapports statistiques et analytiques.",
        },
        {
            "name": "Tableaux de bord",
            "description": "Endpoints pour l'accès aux tableaux de bord personnalisés selon le rôle de l'utilisateur.",
        },
        {"name": "Santé", "description": "Endpoints pour vérifier l'état du service."},
    ],
    contact={"name": "Équipe de développement", "email": "support@ecole-rdc.com"},
    license_info={"name": "Propriétaire", "url": "https://ecole-rdc.com/license"},
)

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # En production, spécifiez les origines autorisées
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Middleware de sécurité multi-tenant
app.add_middleware(ReportingSecurityMiddleware)
app.add_middleware(TenantIsolationMiddleware)

# Inclure les routeurs
app.include_router(reports.router, prefix="/api")
app.include_router(dashboards.router, prefix="/api")
app.include_router(security_monitoring.router, prefix="/api")
app.include_router(monitoring.router, prefix="/api")

# Enregistrement des gestionnaires d'exceptions
app.add_exception_handler(NotFoundException, not_found_exception_handler)
app.add_exception_handler(ConflictException, conflict_exception_handler)
app.add_exception_handler(ValidationException, validation_exception_handler)
app.add_exception_handler(
    PermissionDeniedException, permission_denied_exception_handler
)
app.add_exception_handler(DatabaseException, database_exception_handler)
app.add_exception_handler(
    ServiceUnavailableException, service_unavailable_exception_handler
)
app.add_exception_handler(
    ReportGenerationException, report_generation_exception_handler
)
app.add_exception_handler(CacheException, cache_exception_handler)


@app.on_event("startup")
async def startup_event():
    """Exécuté au démarrage de l'application"""
    logger = logging.getLogger(settings.SERVICE_NAME)
    logger.info(f"Démarrage du service {settings.SERVICE_NAME} v{settings.VERSION}")

    # Initialiser les informations de monitoring
    init_service_info()
    logger.info("Monitoring Prometheus initialisé")

    # Initialiser la base de données
    try:
        await init_db()
        logger.info("Base de données initialisée avec succès")
    except Exception as e:
        logger.error(f"Erreur lors de l'initialisation de la base de données: {str(e)}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Exécuté à l'arrêt de l'application"""
    logger = logging.getLogger(settings.SERVICE_NAME)
    logger.info(f"Arrêt du service {settings.SERVICE_NAME}")

    # Fermer les connexions externes
    await close_service_clients()
    await close_redis_client()


@app.get("/")
async def root():
    """Point d'entrée racine du service"""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.VERSION,
        "status": "running",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/health")
async def health_check():
    """Vérifie l'état de santé du service"""
    return {
        "status": "healthy",
        "service": settings.SERVICE_NAME,
        "version": settings.VERSION,
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Middleware pour journaliser les requêtes et collecter les métriques"""
    logger = logging.getLogger(settings.SERVICE_NAME)
    start_time = time.time()

    # Traiter la requête
    response = await call_next(request)

    # Calculer la durée
    duration = time.time() - start_time

    # Collecter les métriques Prometheus
    http_requests_total.labels(
        method=request.method,
        endpoint=request.url.path,
        status_code=str(response.status_code),
    ).inc()

    http_request_duration_seconds.labels(
        method=request.method, endpoint=request.url.path
    ).observe(duration)

    # Journaliser
    logger.info(
        f"{request.method} {request.url.path} - {response.status_code} - {duration:.3f}s"
    )

    return response


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=True,
        log_level=settings.LOG_LEVEL.lower(),
    )
