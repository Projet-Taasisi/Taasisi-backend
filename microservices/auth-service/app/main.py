import logging
from datetime import datetime, timezone
from typing import Any

import uvicorn
from aio_pika.exceptions import AMQPError
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.api.monitoring import router as monitoring_router
from app.api.superadmin import router as superadmin_router  # Module SuperAdmin
from app.core.cache import close_redis_pool, get_redis, init_redis_pool
from app.core.config import settings
from app.core.messaging import close_rabbitmq, init_rabbitmq, publish_event
from app.core.metrics import measure_execution_time, setup_prometheus_metrics
from app.db.session import close_db, get_db_session, init_db
from app.utils.init_db import init_default_data
from app.core.enhanced_security import EnhancedSecurityMiddleware
from app.middleware.rate_limiting import RateLimitingMiddleware
from app.utils.performance import (
    init_auth_performance_optimizations,
    cleanup_auth_performance_resources,
)

# Configuration du logging
logger = logging.getLogger(__name__)

# Description de l'API pour la documentation
DESCRIPTION = """
Le service d'authentification est le point central pour la gestion des identités
et des accès au sein de la plateforme de gestion scolaire.

Fonctionnalités principales :
- **Authentification**: Connexion par email/mot de passe et jetons JWT.
- **Autorisation**: Gestion des rôles et des permissions.
- **Gestion des utilisateurs**: Création, lecture, mise à jour et suppression
  (CRUD) des utilisateurs.
"""

app = FastAPI(
    title=settings.PROJECT_NAME,
    description=DESCRIPTION,
    version=settings.VERSION,
    docs_url=settings.DOCS_URL,
    redoc_url=settings.REDOC_URL,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
)

# Configuration des CORS sécurisée
if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Tenant-ID",
            "X-Request-ID",
            "Accept",
            "Origin",
            "User-Agent",
        ],
        expose_headers=["X-Rate-Limit-Remaining", "X-Rate-Limit-Reset"],
    )

# Middleware de sécurité renforcée
app.add_middleware(EnhancedSecurityMiddleware)

# Middleware de limitation de taux
app.add_middleware(RateLimitingMiddleware)

# Mise en place des métriques Prometheus
setup_prometheus_metrics(app)

# Inclusion des routeurs de l'API
# Note: Le Gateway retire le préfixe /api, donc le service doit servir à la racine
# ou le Gateway doit inclure le préfixe dans sa configuration cible.
# Configuration actuelle: Gateway envoie "connexion/..." -> Service reçoit "connexion/..."
app.include_router(auth_router, prefix="", tags=["Authentication"])
app.include_router(users_router, prefix="/users", tags=["Users"])
app.include_router(monitoring_router, prefix="", tags=["Monitoring"])
app.include_router(superadmin_router, prefix="", tags=["SuperAdmin - Gestion SaaS"])


@app.on_event("startup")
@measure_execution_time(operation_name="app_startup", log_level="INFO")
async def startup_event() -> None:
    """Initialise toutes les connexions et les données au démarrage."""
    logger.info(
        "Démarrage de %s v%s...",
        settings.PROJECT_NAME,
        settings.VERSION,
    )
    try:
        await init_db()

        # Initialisation de Redis
        try:
            await init_redis_pool()
            logger.info("Redis initialisé avec succès")
        except Exception as e:
            logger.warning(f"Redis non disponible, continuons sans: {e}")
            # Le service peut fonctionner sans Redis pour les tests

        # Initialisation de RabbitMQ (optionnel pour le développement)
        try:
            await init_rabbitmq()
        except Exception as e:
            logger.warning(f"RabbitMQ non disponible, continuons sans: {e}")
            # Le service peut fonctionner sans RabbitMQ pour les tests
        await init_auth_performance_optimizations()

        async with get_db_session(settings.DEFAULT_TENANT_ID) as db:
            await init_default_data(db)

        try:
            await publish_event(
                event_type="service.started",
                payload={
                    "service": "auth",
                    "version": settings.VERSION,
                    "startup_time": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception as e:
            logger.warning(f"Impossible de publier l'événement de démarrage: {e}")
    except Exception:
        logger.exception(
            "Échec critique lors du démarrage du service. L'application va s'arrêter."
        )
        raise

    logger.info("Service d'authentification démarré avec succès.")


@app.on_event("shutdown")
@measure_execution_time(operation_name="app_shutdown", log_level="INFO")
async def shutdown_event() -> None:
    """Ferme proprement toutes les connexions lors de l'arrêt."""
    logger.info("Arrêt du service d'authentification...")
    try:
        await publish_event(
            event_type="service.stopped",
            payload={
                "service": "auth",
                "version": settings.VERSION,
                "shutdown_time": datetime.now(timezone.utc).isoformat(),
            },
        )
    except (AMQPError, Exception) as e:
        logger.warning("Impossible de publier l'événement d'arrêt : %s", e)

    try:
        await cleanup_auth_performance_resources()
        await close_rabbitmq()
        await close_redis_pool()
        await close_db()
        logger.info("Toutes les connexions ont été fermées correctement.")
    except Exception:
        logger.exception("Erreur lors de la fermeture des connexions.")


@app.get("/", tags=["Health Check"])
@measure_execution_time(operation_name="root_endpoint")
async def root() -> dict[str, str]:
    """Endpoint racine pour une vérification de base du service."""
    return {
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "online",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/health", tags=["Health Check"])
@measure_execution_time(operation_name="health_check")
async def health_check() -> dict[str, Any]:
    """Vérifie l'état de santé complet du service et de ses dépendances."""
    health_status: dict[str, Any] = {
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "overall_status": "healthy",
        "checks": {},
    }
    is_healthy = True

    # Vérification de la base de données
    try:
        async with get_db_session(settings.DEFAULT_TENANT_ID) as db:
            await db.execute(text("SELECT 1"))
        health_status["checks"]["database"] = {"status": "healthy"}
    except SQLAlchemyError:
        logger.exception("Health check (DB) a échoué.")
        health_status["checks"]["database"] = {
            "status": "unhealthy",
            "details": "Erreur de connexion à la base de données.",
        }
        is_healthy = False

    # Vérification de Redis
    try:
        redis_client = get_redis()
        if redis_client:
            await redis_client.ping()
            health_status["checks"]["redis"] = {"status": "healthy"}
        else:
            health_status["checks"]["redis"] = {
                "status": "unhealthy",
                "details": "Client Redis non initialisé.",
            }
            is_healthy = False
    except (RedisError, AssertionError) as e:
        logger.exception("Health check (Redis) a échoué.")
        health_status["checks"]["redis"] = {
            "status": "unhealthy",
            "details": f"Erreur de connexion à Redis: {str(e)}",
        }
        is_healthy = False

    # Vérification de RabbitMQ (optionnel)
    try:
        success = await publish_event(
            event_type="service.health_check",
            payload={
                "service": "auth",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
        if success:
            health_status["checks"]["rabbitmq"] = {"status": "healthy"}
        else:
            health_status["checks"]["rabbitmq"] = {
                "status": "degraded",
                "details": "RabbitMQ non disponible (service fonctionne sans).",
            }
    except (AMQPError, ConnectionError):
        logger.warning("RabbitMQ non disponible pour health check.")
        health_status["checks"]["rabbitmq"] = {
            "status": "degraded",
            "details": "RabbitMQ non disponible (service fonctionne sans).",
        }
        # Ne pas marquer le service comme unhealthy pour RabbitMQ

    if not is_healthy:
        health_status["overall_status"] = "unhealthy"

    return health_status


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.RELOAD,
        debug=True,
        log_level=settings.LOG_LEVEL.lower(),
    )
