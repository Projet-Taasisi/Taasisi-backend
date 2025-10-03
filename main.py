from fastapi import FastAPI, Depends, Request, Response
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from contextvars import ContextVar
import time
import logging
from typing import Callable

# Import des modules multi-tenant
from app.core.tenant import TenantMiddleware, get_tenant_id, TenantContext
from app.core.cache import TenantCache
from app.core.audit import AuditService
from app.db.optimize_tenant import TenantQueryOptimizer

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("app.log")
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Plateforme d'Implication Parentale Scolaire",
    description="API pour la gestion des écoles secondaires à Bunia/Goma - Architecture Multi-Tenant",
    version="0.2.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url="/api/redoc"
)

# Classe pour middleware de performances
class PerformanceMiddleware:
    async def __call__(self, request: Request, call_next: Callable) -> Response:
        start_time = time.time()
        
        # Récupérer l'information du tenant pour la journalisation
        tenant_id = None
        try:
            tenant_id = TenantContext.get_tenant_id()
        except:
            pass
        
        # Traiter la requête
        response = await call_next(request)
        
        # Calculer le temps de traitement
        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = str(process_time)
        
        # Journaliser les requêtes lentes (> 1 seconde)
        if process_time > 1.0:
            logger.warning(
                f"Requête lente: {request.method} {request.url.path} - "
                f"Temps: {process_time:.2f}s - Tenant: {tenant_id}"
            )
        
        return response

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # À remplacer par les domaines spécifiques en production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ajouter les middlewares dans l'ordre approprié
app.add_middleware(PerformanceMiddleware)
app.add_middleware(TenantMiddleware)

# Importation des routes
from app.api import router
from app.api.admin.router import router as admin_router

# Inclusion des routeurs
app.include_router(router, prefix="/api")
app.include_router(admin_router, prefix="/api/admin", tags=["Administration"])

@app.get("/")
async def root():
    return {
        "message": "Bienvenue sur l'API de la Plateforme d'Implication Parentale Scolaire",
        "status": "online",
        "version": "0.2.0",
        "architecture": "multi-tenant"
    }

@app.get("/tenant-info")
async def tenant_info(tenant_id: int = Depends(get_tenant_id), request: Request = None):
    """Endpoint de diagnostic pour afficher les informations du tenant actuel"""
    # Récupérer les informations de base du tenant
    from app.db.database import get_db
    from app.db.models.ecoles import Ecole
    
    db = next(get_db())
    tenant = None
    
    if tenant_id:
        tenant = db.query(Ecole).filter(Ecole.id == tenant_id).first()
    
    # Information de cache
    cached_data = {
        "active": True,
        "type": "memory" if "TenantCache" in globals() else "redis"
    }
    
    # Journaliser l'accès au tenant info pour des raisons de sécurité
    if request and tenant_id:
        AuditService.log_action(
            db=db,
            action="TENANT_INFO",
            entity_type="Diagnostic",
            entity_id=str(tenant_id),
            details="Accès aux informations de diagnostic du tenant",
            ip_address=request.client.host if request else None
        )
    
    return {
        "tenant_id": tenant_id,
        "tenant_name": tenant.nom if tenant else None,
        "tenant_active": tenant.est_active if tenant else None,
        "cache": cached_data,
        "api_version": "0.2.0"
    }

@app.get("/system-info")
async def system_info():
    """Endpoint de diagnostic pour les informations système"""
    import platform
    import psutil
    
    return {
        "system": platform.system(),
        "python_version": platform.python_version(),
        "cpu_usage": psutil.cpu_percent(),
        "memory_usage": psutil.virtual_memory().percent,
        "disk_usage": psutil.disk_usage('/').percent,
        "cache_active": True
    }

# Événements de démarrage et d'arrêt de l'application
@app.on_event("startup")
async def startup_event():
    logger.info("Démarrage de l'application multi-tenant")
    # Vider le cache au démarrage pour éviter les données périmées
    TenantCache.flush_all()
    logger.info("Cache vidé avec succès")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Arrêt de l'application multi-tenant")

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
    