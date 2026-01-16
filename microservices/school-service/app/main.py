"""Application principale FastAPI pour le service de gestion des écoles."""

import logging
import os

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi_cache import FastAPICache
from fastapi_cache.backends.redis import RedisBackend
from redis import asyncio as aioredis
from contextlib import asynccontextmanager

from app.api import (
    catalogue,
    classes_cours,
    ecoles,
    eleves,
    discipline,
    emplois_temps,
    parent,
    fiche_eleve,
    rapports,
    # notifications,  # Temporairement désactivé
)
from app.api.v1 import grades

from app.api.api_v1.endpoints import user_school_links
from app.core.config import settings
from app.core.security import validate_jwt_token, validate_tenant_access, SecurityError
from app.db.database import Base, engine
from app.middleware.rate_limiting import (
    RateLimitMiddleware,
    init_rate_limiter,
    close_rate_limiter,
)
from app.utils.performance import (
    init_performance_optimizations,
    cleanup_performance_resources,
)

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Création des tables de la base de données. Pour la production, Alembic est
# recommandé.
Base.metadata.create_all(bind=engine)


# Gestionnaire de cycle de vie de l'application
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestionnaire de cycle de vie de l'application"""
    # Démarrage
    logger.info("Démarrage du service de gestion des écoles...")

    try:
        # Initialisation du cache Redis
        redis = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
        await redis.ping()
        FastAPICache.init(RedisBackend(redis), prefix="fastapi-cache")
        logger.info("Connexion à Redis réussie et cache initialisé.")
    except Exception as e:
        logger.error(f"Erreur de connexion à Redis: {e}")

    # Initialiser le rate limiter
    await init_rate_limiter()

    # Initialiser les optimisations de performance
    await init_performance_optimizations()

    logger.info("Service de gestion des écoles démarré avec succès")

    yield

    # Arrêt
    logger.info("Arrêt du service de gestion des écoles...")

    # Fermer le rate limiter
    await close_rate_limiter()

    # Nettoyer les ressources de performance
    await cleanup_performance_resources()

    logger.info("Service de gestion des écoles arrêté")


# Initialisation de l'application FastAPI
app = FastAPI(
    lifespan=lifespan,
    title="Service de Gestion des Écoles",
    description="""
    API complète pour la gestion des écoles, classes, élèves et cours.

    ## Fonctionnalités principales

    * **Gestion des écoles** - CRUD complet des établissements
    * **Gestion des classes** - Organisation académique et élèves
    * **Système de présence** - Appel quotidien et rapports consolidés
    * **Discipline scolaire** - Incidents et sanctions
    * **Évaluations** - Notes et bulletins
    * **Catalogue des cours** - Matières et programmes

    ## Nouveautés v1.1.0

    * **Rapports consolidés de présence** - Pour directeurs des études
    * **Justification groupée** - Traitement en masse des absences
    * **Notifications automatiques** - Alertes pour absences répétées
    * **Cache Redis** - Performance optimisée

    ## Authentification

    Tous les endpoints nécessitent une authentification JWT avec des
    rôles spécifiques :
    - `admin` : Accès complet
    - `directeur_etudes` : Gestion académique et rapports
    - `directeur_discipline` : Gestion disciplinaire
    - `enseignant` : Prise d'appel et saisie de notes
    - `secretaire` : Gestion administrative
    """,
    version="1.1.0",
    contact={
        "name": "Équipe Développement École",
        "email": "dev@ecole-bunia.cd",
    },
    license_info={
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT",
    },
    openapi_tags=[
        {
            "name": "Monitoring",
            "description": "Endpoints de surveillance et santé du service",
        },
        {
            "name": "Écoles",
            "description": "Gestion des établissements scolaires",
        },
        {
            "name": "Élèves",
            "description": "Gestion des élèves et inscriptions",
        },
        {
            "name": "Classes",
            "description": "Organisation des classes et cours",
        },
        {
            "name": "Présence",
            "description": "Système d'appel quotidien et gestion des présences",
        },
        {
            "name": "Rapports de Présence",
            "description": "Rapports consolidés pour directeurs des études",
        },
        {
            "name": "Discipline",
            "description": "Gestion des incidents et sanctions disciplinaires",
        },
        {
            "name": "Justifications",
            "description": "Justification groupée des absences et retards",
        },
        {
            "name": "Notes",
            "description": "Évaluations et bulletins scolaires",
        },
        {
            "name": "Catalogue des Cours",
            "description": "Matières et programmes d'enseignement",
        },
        {
            "name": "User School Links",
            "description": "Associations utilisateurs-écoles et rôles",
        },
        {
            "name": "Notifications",
            "description": "Alertes automatiques pour absences répétées",
        },
    ],
)

# Configuration sécurisée des CORS
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
)

# Middleware de rate limiting
app.add_middleware(RateLimitMiddleware)


# Middleware de sécurité
@app.middleware("http")
async def security_middleware(request: Request, call_next):
    """Middleware de sécurité avec validation JWT et headers sécurisés"""
    response = None

    try:
        # Endpoints publics (pas d'authentification requise)
        public_endpoints = ["/", "/health", "/docs", "/openapi.json", "/redoc"]

        if request.url.path not in public_endpoints:
            # Vérifier la présence du token d'authentification
            auth_header = request.headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Token d'authentification requis"},
                )

            # Extraire et valider le token
            token = auth_header.split(" ")[1]
            try:
                token_data = validate_jwt_token(token)
                tenant_id = validate_tenant_access(token_data)

                # Ajouter les informations d'authentification à la requête
                request.state.user = token_data
                request.state.tenant_id = tenant_id

            except SecurityError as e:
                return JSONResponse(
                    status_code=401,
                    content={"detail": f"Authentification échouée: {str(e)}"},
                )

        # Traiter la requête
        response = await call_next(request)

    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content={"detail": e.detail})
    except Exception as e:
        logger.error(f"Erreur middleware sécurité: {e}")
        return JSONResponse(
            status_code=500, content={"detail": "Erreur interne du serveur"}
        )

    # Ajouter les headers de sécurité
    if response:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://cdn.jsdelivr.net"
        )
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    return response


# --- Endpoints de base ---


@app.get("/", tags=["Monitoring"])
async def root():
    """Endpoint racine pour vérifier que le service est opérationnel."""
    return {
        "message": "Service de gestion des écoles opérationnel",
        "status": "online",
        "version": "1.0.0",
    }


@app.get("/health", tags=["Monitoring"])
async def health_check():
    """Vérifie l'état de santé complet du service et de ses dépendances."""
    from datetime import datetime, timezone
    from sqlalchemy import text
    import redis.asyncio as redis
    import aio_pika

    health_status = {
        "service": "School Service",
        "version": "1.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "overall_status": "healthy",
        "checks": {},
    }
    is_healthy = True

    # Vérification de la base de données (synchrone)
    try:
        from app.db.database import SessionLocal

        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            health_status["checks"]["database"] = {"status": "healthy"}
        finally:
            db.close()
    except Exception as e:
        health_status["checks"]["database"] = {
            "status": "unhealthy",
            "details": f"Erreur de connexion à la base de données: {str(e)}",
        }
        is_healthy = False

    # Vérification de Redis
    try:
        redis_url = os.getenv("REDIS_URL", "redis://redis:6379/1")
        redis_client = redis.from_url(
            redis_url, encoding="utf-8", decode_responses=True
        )
        await redis_client.ping()
        await redis_client.close()
        health_status["checks"]["redis"] = {"status": "healthy"}
    except Exception as e:
        health_status["checks"]["redis"] = {
            "status": "unhealthy",
            "details": f"Erreur de connexion à Redis: {str(e)}",
        }
        is_healthy = False

    # Vérification de RabbitMQ (avec credentials corrects)
    try:
        rabbitmq_url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/")
        connection = await aio_pika.connect_robust(rabbitmq_url, timeout=5.0)
        await connection.close()
        health_status["checks"]["rabbitmq"] = {"status": "healthy"}
    except Exception as e:
        health_status["checks"]["rabbitmq"] = {
            "status": "unhealthy",
            "details": f"Erreur de connexion à RabbitMQ: {str(e)}",
        }
        is_healthy = False

    if not is_healthy:
        health_status["overall_status"] = "unhealthy"

    return health_status


# --- Inclusion des routeurs de l'API ---
app.include_router(ecoles.router, prefix="/api/ecoles", tags=["Écoles"])
app.include_router(eleves.router, prefix="/api/eleves", tags=["Élèves"])
app.include_router(
    catalogue.router, prefix="/api/catalogue", tags=["Catalogue des Cours"]
)
app.include_router(
    classes_cours.router, prefix="/api/classes", tags=["Cours par Classe"]
)
app.include_router(
    user_school_links.router,
    prefix="/api",
    tags=["User School Links"],
)
app.include_router(discipline.router)
app.include_router(emplois_temps.router, prefix="/api", tags=["Emploi du Temps"])
app.include_router(parent.router, prefix="/api", tags=["Interface Parent"])
app.include_router(fiche_eleve.router, prefix="/api", tags=["Fiches Élève"])
app.include_router(rapports.router, prefix="/api", tags=["Rapports & Analytics"])
app.include_router(grades.router, prefix="/api/grades", tags=["Notes"])
# app.include_router(
#     notifications.router, prefix="/api", tags=["Notifications"]
# )

# --- Événements de cycle de vie de l'application ---

# --- Point d'entrée pour Uvicorn ---

if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8002"))
    host = os.getenv("HOST", "0.0.0.0")
    is_development = os.getenv("ENVIRONMENT", "prod").lower() == "dev"

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=is_development,
    )
