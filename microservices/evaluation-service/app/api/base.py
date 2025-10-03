"""
Configuration de base pour les routes API du service d'évaluation.

Ce module centralise tous les routers API du service d'évaluation
pour une gestion plus facile des endpoints.
"""
from fastapi import APIRouter

# Importer tous les routers
from app.api import evaluations, bulletins, periodes, validations, metrics, monitoring
from app.api.evaluations import router as evaluations_router
from app.api.bulletins import router as bulletins_router
from app.api.periodes import router as periodes_router
from app.api.validations import router as validations_router

# Router principal qui inclura tous les autres routers
api_router = APIRouter()

# Endpoint de test simple sans authentification
@api_router.get("/test")
async def test_endpoint():
    """Endpoint de test simple pour vérifier la connectivité API"""
    return {"status": "ok", "service": "evaluation-service", "message": "API accessible"}

# Endpoint pour lister les évaluations sans authentification (pour tests)
@api_router.get("/evaluations-test")
async def get_evaluations_test():
    """Endpoint de test pour les évaluations sans authentification"""
    return {"evaluations": [], "message": "Endpoint accessible", "note": "Authentification requise pour données réelles"}

# Endpoint pour lister les notes sans authentification (pour tests)
@api_router.get("/notes-test")
async def get_notes_test():
    """Endpoint de test pour les notes sans authentification"""
    return {"notes": [], "message": "Endpoint accessible", "note": "Authentification requise pour données réelles"}

# Inclure les routers spécifiques avec leurs tags pour la documentation OpenAPI
api_router.include_router(
    evaluations_router, prefix="/evaluations", tags=["Évaluations et Notes"]
)
api_router.include_router(
    bulletins_router, prefix="/bulletins", tags=["Bulletins Scolaires"]
)
api_router.include_router(
    periodes_router, prefix="/périodes", tags=["Périodes Académiques"]
)
api_router.include_router(
    validations_router,
    prefix="/validations",
    tags=["Validations et Modifications"]
)
api_router.include_router(
    monitoring.router,
    tags=["Monitoring et Métriques"]
)
