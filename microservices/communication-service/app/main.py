"""
Application principale pour le service de communication
Gère les notifications, les communiqués, les événements et les messages directs
"""
import os
import logging
from fastapi import FastAPI, Depends, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from .db.database import init_db, close_db, get_tenant_db_engine, get_db, Base
from .db.session import get_db_session
from sqlalchemy import text
from .core.config import settings
# Import des APIs de communication (temporairement désactivé pour éviter erreurs d'import)
# from .api import notifications, communications, communiques, evenements, messages, preferences
from .utils.auth import verify_token
from .helpers import setup_redis, close_redis, setup_rabbitmq, close_rabbitmq
from .utils.cache import get_redis
from .utils.metrics import MetricsMiddleware
from .utils.performance import init_performance_optimizations, cleanup_performance_resources
from .middleware.rate_limiting import init_rate_limiter
# from .models.communication import *  # Temporairement désactivé

# Configuration du logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("communication-service")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestionnaire du cycle de vie de l'application
    """
    # Initialisation des dépendances
    logger.info("Initialisation des connexions à la base de données...")
    await init_db()
    
    logger.info("Initialisation de la connexion à RabbitMQ...")
    await setup_rabbitmq()
    
    logger.info("Initialisation de la connexion à Redis...")
    await setup_redis()
    
    # Initialiser les optimisations de performance
    logger.info("Initialisation des optimisations de performance...")
    redis_client = await get_redis()
    await init_performance_optimizations(redis_client)
    await init_rate_limiter(redis_client)
    
    logger.info("Service de communication démarré")
    yield
    
    # Fermeture des connexions à la fin
    logger.info("Fermeture des connexions à la base de données...")
    await close_db()
    
    logger.info("Fermeture de la connexion à RabbitMQ...")
    await close_rabbitmq()
    
    logger.info("Fermeture de la connexion à Redis...")
    await close_redis()
    
    # Nettoyer les ressources de performance
    logger.info("Nettoyage des ressources de performance...")
    await cleanup_performance_resources()
    
    logger.info("Service de communication arrêté")

# Création de l'application FastAPI
app = FastAPI(
    title="Service de Communication",
    description="Service pour gérer les communications dans le système éducatif",
    version="1.0.0",
    lifespan=lifespan
)

# Configuration du middleware CORS SÉCURISÉ
allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8080").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,  # Origines spécifiques seulement
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],  # Méthodes spécifiques
    allow_headers=["Authorization", "Content-Type", "X-Tenant-ID", "X-Request-ID"],  # Headers spécifiques
)

# Middleware pour collecter des métriques de performance
app.add_middleware(MetricsMiddleware)

# Middleware de rate limiting
from .middleware.rate_limiting import rate_limit_middleware
app.middleware("http")(rate_limit_middleware)

# MIDDLEWARE DE SÉCURITÉ MULTI-TENANT RENFORCÉ
@app.middleware("http")
async def security_middleware(request: Request, call_next):
    """
    Middleware de sécurité renforcé avec headers de sécurité et isolation tenant
    """
    # Exclure les endpoints publics
    public_paths = ["/", "/health", "/docs", "/redoc", "/openapi.json"]
    if request.url.path in public_paths:
        response = await call_next(request)
        # Ajouter headers de sécurité même pour endpoints publics
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
    
    # SÉCURITÉ CRITIQUE: Validation JWT obligatoire
    from .core.security import verify_token_strict, validate_tenant_access
    
    try:
        # Validation stricte du token
        user_data = await verify_token_strict(request)
        
        # Validation et isolation tenant
        tenant_id = await validate_tenant_access(request, user_data)
        
        # Préparer la connexion à la base de données pour ce tenant
        engine = await get_tenant_db_engine(tenant_id)
        
        # Si c'est un nouveau tenant, créer les tables
        async with engine.begin() as conn:
            # Vérifier si les tables existent déjà
            result = await conn.execute("SELECT to_regclass('communications')")
            table_exists = await result.scalar()
            
            if not table_exists:
                logger.info(f"Création des tables pour le tenant: {tenant_id}")
                # await conn.run_sync(Base.metadata.create_all)  # Temporairement désactivé
        
    except HTTPException as e:
        return JSONResponse(
            status_code=e.status_code,
            content={"detail": e.detail}
        )
    except Exception as e:
        logger.error(f"Erreur middleware sécurité: {e}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Erreur interne du serveur"}
        )
    
    # Continuer le traitement de la requête
    response = await call_next(request)
    
    # Ajouter headers de sécurité à toutes les réponses
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Request-ID"] = getattr(request.state, 'request_id', 'unknown')
    
    return response

# Endpoint de test
@app.get("/")
async def root():
    """
    Endpoint de test pour vérifier que le service est opérationnel
    """
    return {"message": "Service de communication opérationnel"}

# Endpoint pour vérifier la santé du service
@app.get("/health")
async def health_check():
    """
    Endpoint pour vérifier la santé du service
    """
    status = {"status": "healthy", "services": {}}
    all_healthy = True
    
    try:
        # Vérifier la connexion à la base de données
        async with get_db_session(settings.DEFAULT_TENANT_ID) as db:
            await db.execute(text("SELECT 1"))
            status["services"]["database"] = "connected"
    except Exception as e:
        logger.error(f"Erreur de connexion à la base de données: {str(e)}")
        status["services"]["database"] = {"status": "disconnected", "error": str(e)}
        all_healthy = False
    
    try:
        # Vérifier la connexion à Redis
        redis = await get_redis()
        if redis:
            await redis.ping()
            status["services"]["redis"] = "connected"
        else:
            status["services"]["redis"] = "disabled"
    except Exception as e:
        logger.error(f"Erreur de connexion à Redis: {str(e)}")
        status["services"]["redis"] = {"status": "disconnected", "error": str(e)}
        all_healthy = False
    
    try:
        # Vérifier la connexion à RabbitMQ
        from .utils.messaging import RabbitMQConnection
        
        channel = await RabbitMQConnection.get_channel()
        if channel and not channel.is_closed:
            status["services"]["rabbitmq"] = "connected"
        else:
            status["services"]["rabbitmq"] = "disabled"
    except Exception as e:
        logger.error(f"Erreur de connexion à RabbitMQ: {str(e)}")
        status["services"]["rabbitmq"] = {"status": "disconnected", "error": str(e)}
        all_healthy = False
    
    if not all_healthy:
        status["status"] = "degraded"
        return JSONResponse(status_code=200, content=status)
    
    return status

# Routeurs API temporairement désactivés pour éviter les erreurs d'import
# app.include_router(
#     notifications.router,
#     prefix="/api/notifications",
#     tags=["notifications"],
#     dependencies=[Depends(verify_token)]
# )

# app.include_router(
#     communications.router,
#     prefix="/api/communications",
#     tags=["communications"],
#     dependencies=[Depends(verify_token)]
# )

# app.include_router(
#     communiques.router,
#     prefix="/api/communiques",
#     tags=["communiques"],
#     dependencies=[Depends(verify_token)]
# )

# app.include_router(
#     evenements.router,
#     prefix="/api/evenements",
#     tags=["evenements"],
#     dependencies=[Depends(verify_token)]
# )

# app.include_router(
#     messages.router,
#     prefix="/api/messages",
#     tags=["messages"],
#     dependencies=[Depends(verify_token)]
# )

# app.include_router(
#     preferences.router,
#     prefix="/api/preferences",
#     tags=["preferences"],
#     dependencies=[Depends(verify_token)]
# )

# Routeur des métriques temporairement désactivé
# app.include_router(
#     metrics.router,
#     prefix="/api/metrics",
#     tags=["metrics"]
# )

# Si ce fichier est exécuté directement
if __name__ == "__main__":
    import uvicorn
    
    # Récupérer les paramètres depuis les variables d'environnement
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8003"))
    
    # Démarrer le serveur avec Uvicorn
    uvicorn.run("app.main:app", host=host, port=port, reload=True)
