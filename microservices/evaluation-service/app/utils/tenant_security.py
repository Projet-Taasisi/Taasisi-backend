"""
Utilitaires de sécurité multi-tenant pour evaluation-service.

Ce module fournit des fonctions pour garantir l'isolation des données
entre écoles et vérifier les autorisations d'accès.
"""
from typing import Optional
from fastapi import Request, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.middleware.tenant_security import (
    get_current_tenant_id,
    get_current_user_payload,
    ensure_tenant_isolation
)


def get_tenant_id_from_request(request: Request) -> int:
    """
    Récupère l'ID de l'école (tenant) depuis la requête validée.
    
    Args:
        request: Objet Request FastAPI
        
    Returns:
        int: ID de l'école
        
    Raises:
        HTTPException: Si le tenant_id n'est pas disponible
    """
    tenant_id = get_current_tenant_id(request)
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant non autorisé"
        )
    
    try:
        return int(tenant_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ID d'école invalide"
        )


def get_user_from_request(request: Request) -> dict:
    """
    Récupère les informations utilisateur depuis la requête validée.
    
    Args:
        request: Objet Request FastAPI
        
    Returns:
        dict: Payload utilisateur du JWT
        
    Raises:
        HTTPException: Si l'utilisateur n'est pas disponible
    """
    user_payload = get_current_user_payload(request)
    if not user_payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utilisateur non authentifié"
        )
    
    return user_payload


def verify_school_access(request: Request, ecole_id: int) -> None:
    """
    Vérifie que l'utilisateur a accès à l'école spécifiée.
    
    Args:
        request: Objet Request FastAPI
        ecole_id: ID de l'école à vérifier
        
    Raises:
        HTTPException: Si l'accès n'est pas autorisé
    """
    tenant_id = get_tenant_id_from_request(request)
    user = get_user_from_request(request)
    
    # Les super admins peuvent accéder à toutes les écoles
    if user.get("role") == "SUPER_ADMIN":
        return
    
    # Vérifier que l'école demandée correspond au tenant autorisé
    if ecole_id != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Accès refusé à l'école {ecole_id}"
        )


def add_tenant_filter(query, model_class, request: Request):
    """
    Ajoute un filtre par ecole_id à une requête SQLAlchemy.
    
    Args:
        query: Requête SQLAlchemy
        model_class: Classe du modèle avec attribut ecole_id
        request: Objet Request FastAPI
        
    Returns:
        Query: Requête filtrée par ecole_id
    """
    tenant_id = get_tenant_id_from_request(request)
    user = get_user_from_request(request)
    
    # Les super admins voient toutes les données
    if user.get("role") == "SUPER_ADMIN":
        return query
    
    # Filtrer par ecole_id pour les autres utilisateurs
    return query.filter(model_class.ecole_id == tenant_id)


async def ensure_record_belongs_to_tenant(
    db: AsyncSession,
    model_class,
    record_id: int,
    request: Request,
    id_field: str = "id"
) -> None:
    """
    Vérifie qu'un enregistrement appartient au tenant autorisé.
    
    Args:
        db: Session de base de données
        model_class: Classe du modèle
        record_id: ID de l'enregistrement
        request: Objet Request FastAPI
        id_field: Nom du champ ID (par défaut "id")
        
    Raises:
        HTTPException: Si l'enregistrement n'existe pas ou n'appartient pas au tenant
    """
    tenant_id = get_tenant_id_from_request(request)
    user = get_user_from_request(request)
    
    # Les super admins peuvent accéder à tous les enregistrements
    if user.get("role") == "SUPER_ADMIN":
        return
    
    # Construire la requête de vérification
    query = select(model_class).filter(
        getattr(model_class, id_field) == record_id,
        model_class.ecole_id == tenant_id
    )
    
    result = await db.execute(query)
    record = result.scalar_one_or_none()
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enregistrement non trouvé ou accès refusé"
        )


def create_tenant_dependency(model_class, id_field: str = "id"):
    """
    Crée une dépendance FastAPI pour vérifier l'appartenance au tenant.
    
    Args:
        model_class: Classe du modèle
        id_field: Nom du champ ID
        
    Returns:
        Fonction de dépendance FastAPI
    """
    async def verify_tenant_record(
        record_id: int,
        request: Request,
        db: AsyncSession = Depends(get_async_db)
    ):
        await ensure_record_belongs_to_tenant(
            db, model_class, record_id, request, id_field
        )
        return record_id
    
    return verify_tenant_record


class TenantSecurityMixin:
    """
    Mixin pour ajouter la sécurité multi-tenant aux services.
    """
    
    @staticmethod
    def filter_by_tenant(query, model_class, request: Request):
        """Filtre une requête par tenant."""
        return add_tenant_filter(query, model_class, request)
    
    @staticmethod
    async def verify_record_access(
        db: AsyncSession,
        model_class,
        record_id: int,
        request: Request,
        id_field: str = "id"
    ):
        """Vérifie l'accès à un enregistrement."""
        await ensure_record_belongs_to_tenant(
            db, model_class, record_id, request, id_field
        )
    
    @staticmethod
    def get_tenant_id(request: Request) -> int:
        """Récupère l'ID du tenant."""
        return get_tenant_id_from_request(request)
    
    @staticmethod
    def get_user(request: Request) -> dict:
        """Récupère l'utilisateur."""
        return get_user_from_request(request)
