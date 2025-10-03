"""
Gestion centralisée des erreurs pour le service de communication.
Fournit des classes d'exception personnalisées et des utilitaires pour
gérer les erreurs de manière cohérente à travers l'application.
"""
from fastapi import HTTPException, status
from typing import Any, Dict, Optional, List, Type
import logging

# Logger dédié aux erreurs
logger = logging.getLogger("communication-service.errors")


class ErrorCode:
    """Codes d'erreur standardisés pour l'application."""
    # Erreurs générales
    VALIDATION_ERROR = "VALIDATION_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"
    NOT_FOUND = "NOT_FOUND"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    
    # Erreurs spécifiques aux communications
    INVALID_RECIPIENT = "INVALID_RECIPIENT"
    MESSAGE_SENDING_FAILED = "MESSAGE_SENDING_FAILED"
    INVALID_CONVERSATION = "INVALID_CONVERSATION"
    
    # Erreurs spécifiques aux notifications
    NOTIFICATION_DELIVERY_FAILED = "NOTIFICATION_DELIVERY_FAILED"
    INVALID_NOTIFICATION_TYPE = "INVALID_NOTIFICATION_TYPE"
    
    # Erreurs spécifiques aux préférences
    INVALID_PREFERENCE_SETTING = "INVALID_PREFERENCE_SETTING"


class AppException(Exception):
    """
    Exception de base pour toutes les exceptions personnalisées de l'application.
    
    Attributes:
        message: Message d'erreur explicatif.
        error_code: Code d'erreur standardisé.
        status_code: Code de statut HTTP correspondant.
        details: Informations supplémentaires sur l'erreur.
    """
    def __init__(
        self,
        message: str,
        error_code: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)
        
        # Logger l'erreur
        logger.error(
            f"AppException: {self.error_code} - {self.message}",
            extra={"data": {"details": self.details, "status_code": self.status_code}}
        )


class ValidationError(AppException):
    """Exception levée pour les erreurs de validation des données."""
    def __init__(
        self,
        message: str = "Erreur de validation des données",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details
        )


class DatabaseError(AppException):
    """Exception levée pour les erreurs de base de données."""
    def __init__(
        self,
        message: str = "Erreur de base de données",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=ErrorCode.DATABASE_ERROR,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details
        )


class NotFoundError(AppException):
    """Exception levée quand une ressource n'est pas trouvée."""
    def __init__(
        self,
        resource_type: str,
        resource_id: Any,
        message: Optional[str] = None
    ):
        if message is None:
            message = f"{resource_type} avec l'ID {resource_id} non trouvé"
        
        super().__init__(
            message=message,
            error_code=ErrorCode.NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
            details={"resource_type": resource_type, "resource_id": resource_id}
        )


class AlreadyExistsError(AppException):
    """Exception levée quand une ressource existe déjà."""
    def __init__(
        self,
        resource_type: str,
        identifier: Dict[str, Any],
        message: Optional[str] = None
    ):
        if message is None:
            message = f"{resource_type} existe déjà avec ces identifiants"
        
        super().__init__(
            message=message,
            error_code=ErrorCode.ALREADY_EXISTS,
            status_code=status.HTTP_409_CONFLICT,
            details={"resource_type": resource_type, "identifier": identifier}
        )


class UnauthorizedError(AppException):
    """Exception levée pour les erreurs d'authentification."""
    def __init__(
        self,
        message: str = "Authentification requise",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=ErrorCode.UNAUTHORIZED,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details
        )


class ForbiddenError(AppException):
    """Exception levée pour les erreurs d'autorisation."""
    def __init__(
        self,
        message: str = "Opération non autorisée",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=ErrorCode.FORBIDDEN,
            status_code=status.HTTP_403_FORBIDDEN,
            details=details
        )


class MessageError(AppException):
    """Exception levée pour les erreurs liées aux messages."""
    def __init__(
        self,
        message: str,
        error_code: str = ErrorCode.MESSAGE_SENDING_FAILED,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status_code,
            details=details
        )


class NotificationError(AppException):
    """Exception levée pour les erreurs liées aux notifications."""
    def __init__(
        self,
        message: str,
        error_code: str = ErrorCode.NOTIFICATION_DELIVERY_FAILED,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status_code,
            details=details
        )


class PreferenceError(AppException):
    """Exception levée pour les erreurs liées aux préférences."""
    def __init__(
        self,
        message: str,
        error_code: str = ErrorCode.INVALID_PREFERENCE_SETTING,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=status_code,
            details=details
        )


# Fonction utilitaire pour convertir les exceptions en réponses HTTP
def convert_exception_to_http_exception(exception: Exception) -> HTTPException:
    """
    Convertit une exception en HTTPException pour une réponse appropriée.
    
    Args:
        exception: L'exception à convertir
        
    Returns:
        Une HTTPException correspondante
    """
    if isinstance(exception, AppException):
        return HTTPException(
            status_code=exception.status_code,
            detail={
                "message": exception.message,
                "error_code": exception.error_code,
                "details": exception.details
            }
        )
    else:
        # Pour les exceptions non gérées, créer une erreur serveur
        logger.exception(
            "Exception non gérée",
            extra={"data": {"exception_type": type(exception).__name__}}
        )
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Une erreur inattendue s'est produite",
                "error_code": "INTERNAL_SERVER_ERROR"
            }
        )


# Gestionnaire d'exceptions pour les endpoints
def handle_exceptions(func):
    """
    Décorateur pour gérer les exceptions dans les endpoints.
    
    Args:
        func: La fonction endpoint à décorer
        
    Returns:
        La fonction décorée qui gère les exceptions
    """
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except AppException as e:
            raise convert_exception_to_http_exception(e)
        except Exception as e:
            raise convert_exception_to_http_exception(e)
    
    return wrapper
