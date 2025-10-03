"""
Application principale FastAPI pour le service de gestion des évaluations.

Intègre RabbitMQ pour les tâches asynchrones et Redis pour le cache.
Architecture multi-tenant standardisée.
Gère le processus de validation des notes: enseignants → titulaires → directeur.
"""
from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import os
from dotenv import load_dotenv

from app.core.config import settings
from app.core.auth import get_current_user
from app.db.database import init_db, close_db, engine
from app.models.base import Base
from app.utils.cache import init_redis_pool, is_redis_connected
from app.core.monitoring import (
    setup_logging,
    setup_prometheus_metrics,
    PrometheusMiddleware,
    RequestLoggingMiddleware,
    get_tenant_id,
    set_tenant_id,
)
from app.middleware.tenant_security import TenantSecurityMiddleware
# Import du router API principal
from app.api.base import api_router

# Import des services
from app.utils.messaging import RabbitMQConnection, setup_consumer, process_message
from app.services.scheduler import init_scheduler, shutdown_scheduler

# Charger les variables d'environnement si un fichier spécifique est défini
dotenv_file = os.getenv("DOTENV_FILE", ".env")
if os.path.exists(dotenv_file):
    load_dotenv(dotenv_file)

# Configuration du logger
logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO")),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("evaluation-service")

# Contexte de démarrage et d'arrêt de l'application
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialiser les connexions et services au démarrage
    try:
        # Initialiser RabbitMQ
        await RabbitMQConnection.initialize()

        # Configurer les consommateurs RabbitMQ
        await setup_consumer(
            "bulletin_generation",
            ["evaluation.generer_bulletins"],
            process_message
        )
        await setup_consumer(
            "rang_calculation",
            ["evaluation.calculer_rangs"],
            process_message
        )
        await setup_consumer(
            "bulletin_publication",
            ["evaluation.publier_bulletins"],
            process_message
        )
        await setup_consumer(
            "validation",
            ["validation.soumission", "validation.verification", "validation.finale"],
            process_message
        )

        # Initialiser Redis
        await init_redis_pool()

        # Initialiser le planificateur de tâches pour les notifications
        init_scheduler()

        logger.info("Service de gestion des évaluations démarré avec RabbitMQ, Redis et planificateur")
    except Exception as e:
        logger.error(f"Erreur lors de l'initialisation des services: {str(e)}")

    # Créer les tables dans la base de données si elles n'existent pas
    # En production, il est recommandé d'utiliser des migrations (Alembic)
    Base.metadata.create_all(bind=engine)

    try:
        yield
    finally:
        # Fermer les connexions à l'arrêt
        logger.info("Arrêt de l'application en cours...")
        await RabbitMQConnection.close()
        await close_redis_pool()
        shutdown_scheduler()
        logger.info("Connexions et planificateur fermés proprement")

# Créer l'application FastAPI avec le contexte de cycle de vie
app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Middleware de sécurité multi-tenant
app.add_middleware(TenantSecurityMiddleware)

# Route racine
@app.get("/", summary="Racine du service d'évaluation")
async def root():
    """
    Endpoint racine pour vérifier que le service est en cours d'exécution
    """
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running"
    }

# Route de vérification de santé
@app.get("/health", summary="Vérification de santé du service")
async def health_check():
    """
    Endpoint de vérification de l'état du service
    """
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "database": "connected",
        "rabbitmq": RabbitMQConnection.is_connected(),
        "redis": await is_redis_connected(),
        "scheduler": "running"
    }

# Route protégée pour vérifier l'authentification
@app.get("/auth-check", summary="Vérification de l'authentification")
async def check_auth(current_user: dict = Depends(get_current_user)):
    """
    Endpoint pour vérifier l'authentification
    """
    return {
        "message": "Authentification réussie",
        "user": current_user
    }

# Inclure le router API principal
app.include_router(api_router, prefix="/api")

# Point d'entrée pour l'exécution directe
if __name__ == "__main__":
    import uvicorn

    # Lancer le serveur uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
