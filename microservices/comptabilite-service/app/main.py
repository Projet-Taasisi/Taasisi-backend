"""
Application principale du service de comptabilité
"""
import os
from fastapi import FastAPI, Depends, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from typing import Optional, Dict, Any
from datetime import datetime
import logging
import time
import secrets
from dotenv import load_dotenv

# Charger les variables d'environnement
load_dotenv()

# Importer les routers et utilitaires
from .api import categories_frais, configurations_frais, factures, paiements, approbations, verification_paiement, monitoring
from .utils.auth import get_tenant_id, verify_token
from .utils.security import (
    rate_limit, 
    detect_suspicious_activity, 
    log_security_event,
    validate_tenant_id
)
from .utils.monitoring import PrometheusMiddleware
from .utils.cache import init_redis_pool, close_redis_pool

# Importations sécurité renforcée
from .core.enhanced_security import (
    ComptabiliteSecurityMiddleware,
    get_security_manager,
    cleanup_security_manager
)
from .middleware.enhanced_rate_limiting import ComptabiliteRateLimitMiddleware
from .utils.enhanced_performance import (
    init_performance_utils,
    cleanup_performance_utils
)

# Configurer le logger
logging_level = os.getenv("LOG_LEVEL", "INFO")
logging.basicConfig(
    level=getattr(logging, logging_level),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("comptabilite-service")

# Créer l'application FastAPI
app = FastAPI(
    title="Service de Comptabilité",
    description="API pour la gestion de la comptabilité et des finances scolaires",
    version="1.0.0",
    docs_url=None if os.getenv("ENVIRONMENT") == "production" else "/docs",
    redoc_url=None if os.getenv("ENVIRONMENT") == "production" else "/redoc",
)

# Middleware de sécurité renforcée (DOIT être ajouté en premier)
app.add_middleware(ComptabiliteSecurityMiddleware)

# Middleware de rate limiting renforcé
app.add_middleware(ComptabiliteRateLimitMiddleware)

# Middleware de sécurité pour les hôtes approuvés
trusted_hosts = os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(",")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=trusted_hosts
)

# Middleware pour la compression GZIP
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Configurer CORS de façon plus restrictive pour les données financières
origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8080").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Tenant-ID", "X-Request-ID"],
    expose_headers=["X-Request-ID", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
    max_age=1800,  # Réduit pour les données financières
)

# Note: Le rate limiting renforcé est maintenant géré par ComptabiliteRateLimitMiddleware
# Middleware legacy conservé pour compatibilité mais désactivé
# class RateLimitMiddleware(BaseHTTPMiddleware): [DÉSACTIVÉ - Remplacé par version renforcée]

# Middleware pour les métriques Prometheus
app.add_middleware(PrometheusMiddleware)

# Middleware pour ajouter des en-têtes de sécurité
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        
        # Ajouter des en-têtes de sécurité
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self';"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        
        # Ajouter un identifiant de requête pour le traçage
        response.headers["X-Request-ID"] = secrets.token_hex(16)
        
        return response

app.add_middleware(SecurityHeadersMiddleware)

# Middleware pour logger les requêtes avec plus d'informations
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    
    # Générer un ID de requête unique
    request_id = secrets.token_hex(8)
    
    # Logger les détails de la requête
    logger.info(f"Request {request_id} started: {request.method} {request.url.path} [Client: {request.client.host if request.client else 'unknown'}]")
    
    try:
        response = await call_next(request)
        process_time = time.time() - start_time
        
        # Logger les détails de la réponse
        logger.info(f"Request {request_id} completed: {response.status_code} in {process_time:.4f}s")
        
        return response
    except Exception as e:
        logger.error(f"Request {request_id} failed: {str(e)}")
        raise

# Middleware pour gérer le tenant_id de façon sécurisée
@app.middleware("http")
async def tenant_middleware(request: Request, call_next):
    # Récupérer le tenant_id de l'en-tête (sera validé correctement dans get_tenant_id)
    tenant_header = request.headers.get("X-Tenant-ID")
    
    if tenant_header:
        # Valider le format du tenant_id
        if not validate_tenant_id(tenant_header):
            log_security_event(
                "INVALID_TENANT_ID_FORMAT",
                {"tenant_id": tenant_header, "client_ip": request.client.host if request.client else "unknown"},
                "WARNING"
            )
            return Response(
                content="Invalid tenant ID format",
                status_code=status.HTTP_400_BAD_REQUEST
            )
    
    response = await call_next(request)
    return response

# Middleware pour contrôler l'accès aux données financières
@app.middleware("http")
async def financial_security_middleware(request: Request, call_next):
    # Liste des chemins sensibles liés aux finances
    financial_paths = [
        "/api/factures",
        "/api/paiements",
        "/api/configurations-frais",
        "/api/approbations",
        "/api/reductions",
        "/api/budgets"
    ]
    
    # Vérifier si le chemin actuel est un chemin financier sensible
    is_financial_endpoint = any(request.url.path.startswith(path) for path in financial_paths)
    
    # Si c'est un endpoint financier, effectuer des vérifications supplémentaires
    if is_financial_endpoint:
        # Journaliser tous les accès aux endpoints financiers pour l'audit
        auth_header = request.headers.get("Authorization", "")
        has_auth = bool(auth_header and auth_header.startswith("Bearer "))
        
        # Collecter des informations pour l'audit
        audit_data = {
            "path": request.url.path,
            "method": request.method,
            "client_ip": request.client.host if request.client else "unknown",
            "has_auth": has_auth,
            "timestamp": datetime.now().isoformat(),
            "user_agent": request.headers.get("User-Agent", "unknown")
        }
        
        # Vérifier s'il s'agit d'une modification (POST, PUT, DELETE) - opération à haut risque
        is_modification = request.method in ["POST", "PUT", "DELETE"]
        
        # Journaliser l'accès avec le niveau approprié
        if is_modification:
            # Journaliser les opérations de modification comme CRITICAL pour examen attentif
            log_security_event(
                "FINANCIAL_DATA_MODIFICATION",
                audit_data,
                "CRITICAL"
            )
        else:
            # Journaliser les opérations de lecture comme INFO
            log_security_event(
                "FINANCIAL_DATA_ACCESS",
                audit_data,
                "INFO"
            )
    
    # Continuer le traitement de la requête
    response = await call_next(request)
    return response

# Événements de démarrage et d'arrêt
@app.on_event("startup")
async def startup_event():
    """
    Initialisation au démarrage de l'application avec sécurité renforcée
    """
    logger.info("🚀 Démarrage du service de comptabilité avec sécurité renforcée...")
    
    try:
        # Initialiser le pool Redis
        await init_redis_pool()
        
        # Initialiser la sécurité renforcée
        security_manager = await get_security_manager()
        logger.info("✅ Sécurité renforcée initialisée")
        
        # Initialiser les utilitaires de performance
        await init_performance_utils()
        logger.info("✅ Utilitaires de performance initialisés")
        
        logger.info("✅ Service de comptabilité démarré avec succès - SÉCURISÉ")
        
    except Exception as e:
        logger.error(f"❌ Erreur lors du démarrage: {e}")
        raise

@app.on_event("shutdown")
async def shutdown_event():
    """
    Nettoyage à l'arrêt de l'application avec sécurité renforcée
    """
    logger.info("🛑 Arrêt du service de comptabilité sécurisé...")
    
    try:
        # Nettoyer les utilitaires de performance
        await cleanup_performance_utils()
        logger.info("✅ Utilitaires de performance nettoyés")
        
        # Nettoyer la sécurité renforcée
        await cleanup_security_manager()
        logger.info("✅ Sécurité renforcée nettoyée")
        
        # Fermer le pool Redis
        await close_redis_pool()
        
        logger.info("✅ Service de comptabilité arrêté proprement - SÉCURISÉ")
        
    except Exception as e:
        logger.error(f"❌ Erreur lors de l'arrêt: {e}")

# Routes de base
@app.get("/")
async def root():
    return {
        "message": "Service de Comptabilité",
        "version": "1.0.0",
        "status": "OK"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "OK",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/api/test")
async def test_endpoint():
    """Endpoint de test simple pour vérifier la connectivité API"""
    return {"status": "ok", "service": "comptabilite-service", "message": "API accessible"}

@app.get("/api/transactions-test")
async def get_transactions_test():
    """Endpoint de test pour les transactions sans authentification"""
    return {"transactions": [], "message": "Endpoint accessible", "note": "Authentification requise pour données réelles"}

@app.get("/api/factures-test")
async def get_factures_test():
    """Endpoint de test pour les factures sans authentification"""
    return {"factures": [], "message": "Endpoint accessible", "note": "Authentification requise pour données réelles"}

# Inclure les routers
app.include_router(
    categories_frais.router,
    prefix="/api/categories-frais",
    tags=["Catégories de frais"]
)

app.include_router(
    configurations_frais.router,
    prefix="/api/configurations-frais",
    tags=["Configurations de frais"]
)

app.include_router(
    factures.router,
    prefix="/api/factures",
    tags=["Factures"]
)

app.include_router(
    paiements.router,
    prefix="/api/paiements",
    tags=["Paiements"],
    dependencies=[Depends(verify_token)]
)

app.include_router(
    verification_paiement.router,
    prefix="/api/verification",
    tags=["Vérification de Paiement"],
    dependencies=[Depends(verify_token)]
)

app.include_router(
    approbations.router,
    prefix="/api/approbations",
    tags=["Approbations"]
)

app.include_router(
    monitoring.router,
    prefix="/api/monitoring",
    tags=["Monitoring"]
)

# Importer et initialiser le planificateur de tâches
from app.tasks.scheduler import init_scheduler

# Variable pour stocker l'instance du planificateur
scheduler = None

@app.on_event("startup")
async def startup_scheduler():
    """Démarre le planificateur lors du démarrage de l'application"""
    global scheduler
    scheduler = init_scheduler()
    logger.info("Planificateur de tâches démarré avec succès")

@app.on_event("shutdown")
async def shutdown_scheduler():
    """Arrête le planificateur lors de l'arrêt de l'application"""
    global scheduler
    if scheduler:
        scheduler.stop()
        logger.info("Planificateur de tâches arrêté avec succès")

# Point d'entrée pour uvicorn
if __name__ == "__main__":
    import uvicorn
    
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8005"))
    
    uvicorn.run("app.main:app", host=host, port=port, reload=True)
