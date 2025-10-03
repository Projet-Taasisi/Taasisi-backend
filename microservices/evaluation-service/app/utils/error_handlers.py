"""
Gestionnaire d'erreurs standardisé pour evaluation-service.

Ce module fournit des classes et fonctions pour une gestion d'erreurs cohérente
à travers tous les endpoints de l'API.
"""
import logging
from typing import Dict, Any, Optional, List
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, NoResultFound
from pydantic import ValidationError

logger = logging.getLogger("evaluation-service.errors")


class EvaluationServiceError(Exception):
    """Exception de base pour evaluation-service."""
    
    def __init__(self, message: str, error_code: str = None, details: Dict[str, Any] = None):
        self.message = message
        self.error_code = error_code or "EVALUATION_ERROR"
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(EvaluationServiceError):
    """Erreur de validation des données."""
    
    def __init__(self, message: str, field_errors: Dict[str, List[str]] = None):
        super().__init__(message, "VALIDATION_ERROR", {"field_errors": field_errors or {}})


class NotFoundError(EvaluationServiceError):
    """Erreur de ressource non trouvée."""
    
    def __init__(self, resource: str, identifier: Any):
        message = f"{resource} avec l'identifiant '{identifier}' non trouvé"
        super().__init__(message, "NOT_FOUND", {"resource": resource, "identifier": str(identifier)})


class PermissionError(EvaluationServiceError):
    """Erreur de permissions insuffisantes."""
    
    def __init__(self, action: str, resource: str = None):
        message = f"Permissions insuffisantes pour {action}"
        if resource:
            message += f" sur {resource}"
        super().__init__(message, "PERMISSION_DENIED", {"action": action, "resource": resource})


class BusinessLogicError(EvaluationServiceError):
    """Erreur de logique métier."""
    
    def __init__(self, message: str, context: Dict[str, Any] = None):
        super().__init__(message, "BUSINESS_LOGIC_ERROR", context or {})


class DatabaseError(EvaluationServiceError):
    """Erreur de base de données."""
    
    def __init__(self, message: str, original_error: Exception = None):
        details = {"original_error": str(original_error)} if original_error else {}
        super().__init__(message, "DATABASE_ERROR", details)


def create_error_response(
    status_code: int,
    message: str,
    error_code: str = None,
    details: Dict[str, Any] = None,
    field_errors: Dict[str, List[str]] = None
) -> Dict[str, Any]:
    """
    Crée une réponse d'erreur standardisée.
    
    Args:
        status_code: Code de statut HTTP
        message: Message d'erreur principal
        error_code: Code d'erreur spécifique à l'application
        details: Détails supplémentaires
        field_errors: Erreurs de validation par champ
        
    Returns:
        Dictionnaire de réponse d'erreur standardisé
    """
    response = {
        "success": False,
        "error": {
            "message": message,
            "code": error_code or "UNKNOWN_ERROR",
            "status_code": status_code
        }
    }
    
    if details:
        response["error"]["details"] = details
    
    if field_errors:
        response["error"]["field_errors"] = field_errors
    
    return response


def handle_database_error(error: Exception) -> HTTPException:
    """
    Gère les erreurs de base de données et les convertit en HTTPException.
    
    Args:
        error: Exception de base de données
        
    Returns:
        HTTPException appropriée
    """
    if isinstance(error, IntegrityError):
        logger.warning(f"Erreur d'intégrité de base de données: {str(error)}")
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=create_error_response(
                status.HTTP_409_CONFLICT,
                "Conflit de données - cette opération viole une contrainte d'intégrité",
                "INTEGRITY_CONSTRAINT_VIOLATION"
            )["error"]
        )
    
    elif isinstance(error, NoResultFound):
        logger.warning(f"Ressource non trouvée: {str(error)}")
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=create_error_response(
                status.HTTP_404_NOT_FOUND,
                "Ressource non trouvée",
                "RESOURCE_NOT_FOUND"
            )["error"]
        )
    
    else:
        logger.error(f"Erreur de base de données non gérée: {str(error)}")
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=create_error_response(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Erreur interne du serveur",
                "INTERNAL_SERVER_ERROR"
            )["error"]
        )


def handle_validation_error(error: ValidationError) -> HTTPException:
    """
    Gère les erreurs de validation Pydantic.
    
    Args:
        error: Erreur de validation Pydantic
        
    Returns:
        HTTPException avec détails de validation
    """
    field_errors = {}
    for err in error.errors():
        field = ".".join(str(loc) for loc in err["loc"])
        if field not in field_errors:
            field_errors[field] = []
        field_errors[field].append(err["msg"])
    
    logger.warning(f"Erreur de validation: {field_errors}")
    
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=create_error_response(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Erreur de validation des données",
            "VALIDATION_ERROR",
            field_errors=field_errors
        )["error"]
    )


def handle_evaluation_service_error(error: EvaluationServiceError) -> HTTPException:
    """
    Gère les erreurs spécifiques à evaluation-service.
    
    Args:
        error: Erreur spécifique au service
        
    Returns:
        HTTPException appropriée
    """
    status_code_map = {
        "NOT_FOUND": status.HTTP_404_NOT_FOUND,
        "VALIDATION_ERROR": status.HTTP_422_UNPROCESSABLE_ENTITY,
        "PERMISSION_DENIED": status.HTTP_403_FORBIDDEN,
        "BUSINESS_LOGIC_ERROR": status.HTTP_400_BAD_REQUEST,
        "DATABASE_ERROR": status.HTTP_500_INTERNAL_SERVER_ERROR
    }
    
    status_code = status_code_map.get(error.error_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    logger.warning(f"Erreur du service ({error.error_code}): {error.message}")
    
    return HTTPException(
        status_code=status_code,
        detail=create_error_response(
            status_code,
            error.message,
            error.error_code,
            error.details
        )["error"]
    )


def create_success_response(
    data: Any = None,
    message: str = "Opération réussie",
    meta: Dict[str, Any] = None
) -> Dict[str, Any]:
    """
    Crée une réponse de succès standardisée.
    
    Args:
        data: Données de la réponse
        message: Message de succès
        meta: Métadonnées supplémentaires (pagination, etc.)
        
    Returns:
        Dictionnaire de réponse de succès standardisé
    """
    response = {
        "success": True,
        "message": message
    }
    
    if data is not None:
        response["data"] = data
    
    if meta:
        response["meta"] = meta
    
    return response


# Décorateur pour la gestion automatique des erreurs
def handle_errors(func):
    """
    Décorateur pour la gestion automatique des erreurs dans les endpoints.
    """
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except EvaluationServiceError as e:
            raise handle_evaluation_service_error(e)
        except ValidationError as e:
            raise handle_validation_error(e)
        except (IntegrityError, NoResultFound) as e:
            raise handle_database_error(e)
        except Exception as e:
            logger.error(f"Erreur non gérée dans {func.__name__}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=create_error_response(
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "Erreur interne du serveur",
                    "INTERNAL_SERVER_ERROR"
                )["error"]
            )
    
    return wrapper
