"""Exceptions personnalisu00e9es pour le service de rapports"""

from fastapi import HTTPException, status


class NotFoundException(Exception):
    """Exception levu00e9e lorsqu'une ressource n'est pas trouvu00e9e"""
    pass


class ConflictException(Exception):
    """Exception levu00e9e lorsqu'il y a un conflit avec les donnu00e9es existantes"""
    pass


class ValidationException(Exception):
    """Exception levu00e9e lorsque les donnu00e9es ne sont pas valides"""
    pass


class PermissionDeniedException(Exception):
    """Exception levu00e9e lorsque l'utilisateur n'a pas les permissions nu00e9cessaires"""
    pass


class DatabaseException(Exception):
    """Exception levu00e9e lors d'erreurs de base de donnu00e9es"""
    pass


class ServiceUnavailableException(Exception):
    """Exception levu00e9e lorsqu'un service externe n'est pas disponible"""
    pass


class ReportGenerationException(Exception):
    """Exception levu00e9e lors d'erreurs pendant la gu00e9nu00e9ration d'un rapport"""
    pass


class CacheException(Exception):
    """Exception levu00e9e lors d'erreurs avec le cache Redis"""
    pass


def http_exception_handler(request, exc):
    """Gestionnaire pour les exceptions HTTP"""
    return {
        "detail": exc.detail,
        "status_code": exc.status_code
    }


def not_found_exception_handler(request, exc):
    """Gestionnaire pour les exceptions NotFoundException"""
    return {
        "detail": str(exc) or "Ressource non trouvu00e9e",
        "status_code": status.HTTP_404_NOT_FOUND
    }


def conflict_exception_handler(request, exc):
    """Gestionnaire pour les exceptions ConflictException"""
    return {
        "detail": str(exc) or "Conflit avec les donnu00e9es existantes",
        "status_code": status.HTTP_409_CONFLICT
    }


def validation_exception_handler(request, exc):
    """Gestionnaire pour les exceptions ValidationException"""
    return {
        "detail": str(exc) or "Donnu00e9es invalides",
        "status_code": status.HTTP_422_UNPROCESSABLE_ENTITY
    }


def permission_denied_exception_handler(request, exc):
    """Gestionnaire pour les exceptions PermissionDeniedException"""
    return {
        "detail": str(exc) or "Permission refusu00e9e",
        "status_code": status.HTTP_403_FORBIDDEN
    }


def database_exception_handler(request, exc):
    """Gestionnaire pour les exceptions DatabaseException"""
    return {
        "detail": str(exc) or "Erreur de base de donnu00e9es",
        "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR
    }


def service_unavailable_exception_handler(request, exc):
    """Gestionnaire pour les exceptions ServiceUnavailableException"""
    return {
        "detail": str(exc) or "Service externe non disponible",
        "status_code": status.HTTP_503_SERVICE_UNAVAILABLE
    }


def report_generation_exception_handler(request, exc):
    """Gestionnaire pour les exceptions ReportGenerationException"""
    return {
        "detail": str(exc) or "Erreur lors de la gu00e9nu00e9ration du rapport",
        "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR
    }


def cache_exception_handler(request, exc):
    """Gestionnaire pour les exceptions CacheException"""
    return {
        "detail": str(exc) or "Erreur de cache",
        "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR
    }
