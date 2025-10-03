"""
Configuration centralisée des routes API du service de communication
"""
from fastapi import APIRouter

# Import des endpoints
from app.api.endpoints import communications
from app.api.endpoints import communiques
from app.api.endpoints import evenements
from app.api.endpoints import messages
from app.api.endpoints import notifications
from app.api.endpoints import preferences
from app.api import notifications_consolidees
from app.api import migration_notifications

# Création du routeur API principal
api_router = APIRouter()

# Inclusion des routes
api_router.include_router(
    communications.router, prefix="/communications", tags=["communications"]
)
api_router.include_router(
    communiques.router, prefix="/communiques", tags=["communiques"]
)
api_router.include_router(
    evenements.router, prefix="/evenements", tags=["evenements"]
)
api_router.include_router(
    messages.router, prefix="/messages", tags=["messages"]
)
api_router.include_router(
    notifications.router, prefix="/notifications", tags=["notifications"]
)
api_router.include_router(
    preferences.router, prefix="/preferences", tags=["preferences"]
)
api_router.include_router(
    notifications_consolidees.router, 
    prefix="/notifications-consolidees", 
    tags=["notifications-consolidees"]
)
api_router.include_router(
    migration_notifications.router, 
    prefix="/migration-notifications", 
    tags=["migration-notifications"]
)
