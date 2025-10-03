"""
Configuration du système de journalisation pour le service de communication.
Permet de suivre en détail le flux des requêtes et les événements importants.
"""
import logging
import sys
import json
from datetime import datetime
from pathlib import Path
from fastapi import Request, Response
import time
import uuid
from typing import Callable, Dict, Any, Optional

# Configuration de base pour tous les loggers
def setup_logging(log_level: str = "INFO") -> None:
    """Configure le système de journalisation global.
    
    Args:
        log_level: Niveau de journalisation (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    numeric_level = getattr(logging, log_level.upper(), None)
    if not isinstance(numeric_level, int):
        raise ValueError(f"Niveau de log invalide : {log_level}")
    
    # Créer le répertoire de logs s'il n'existe pas
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # Formatter pour la console
    console_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Formatter pour les fichiers (JSON)
    class JsonFormatter(logging.Formatter):
        def format(self, record):
            log_record = {
                "timestamp": datetime.utcnow().isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                "module": record.module,
                "function": record.funcName,
                "line": record.lineno
            }
            
            # Ajouter des informations d'exception si présentes
            if record.exc_info:
                log_record["exception"] = {
                    "type": record.exc_info[0].__name__,
                    "value": str(record.exc_info[1]),
                }
            
            # Ajouter des données supplémentaires si présentes
            if hasattr(record, "data") and record.data:
                log_record["data"] = record.data
            
            return json.dumps(log_record)
    
    # Handler pour la console
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(console_formatter)
    
    # Handler pour le fichier de logs général
    file_handler = logging.FileHandler(log_dir / "communication-service.log")
    file_handler.setFormatter(JsonFormatter())
    
    # Handler pour les erreurs
    error_handler = logging.FileHandler(log_dir / "errors.log")
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(JsonFormatter())
    
    # Configurer le logger racine
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(error_handler)
    
    # Configurer des loggers spécifiques
    service_logger = logging.getLogger("communication-service")
    service_logger.setLevel(numeric_level)
    
    # Désactiver la propagation des logs Flask et SQLAlchemy
    logging.getLogger("werkzeug").propagate = False
    logging.getLogger("sqlalchemy.engine").propagate = False


# Middleware pour logger les requêtes et réponses
class RequestLoggingMiddleware:
    """Middleware pour enregistrer les détails des requêtes HTTP et des réponses."""
    
    def __init__(self, app):
        self.app = app
        self.logger = logging.getLogger("communication-service.http")
    
    async def __call__(self, request: Request, call_next: Callable) -> Response:
        # Générer un ID unique pour la requête
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Logger le début de la requête
        start_time = time.time()
        
        # Collecter les informations de la requête
        request_info = {
            "request_id": request_id,
            "method": request.method,
            "url": str(request.url),
            "headers": dict(request.headers),
            "client": request.client.host if request.client else None,
        }
        
        # Essayer de récupérer le corps de la requête
        try:
            body = await request.body()
            if body:
                request_info["body"] = body.decode()
        except Exception:
            request_info["body"] = "Impossible de lire le corps de la requête"
        
        self.logger.info(f"Requête reçue", extra={"data": request_info})
        
        # Traiter la requête
        try:
            response = await call_next(request)
            process_time = time.time() - start_time
            
            # Logger la réponse
            response_info = {
                "request_id": request_id,
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "process_time_ms": round(process_time * 1000, 2)
            }
            
            if response.status_code >= 400:
                self.logger.error(f"Erreur HTTP {response.status_code}", 
                                  extra={"data": response_info})
            else:
                self.logger.info(f"Réponse envoyée", extra={"data": response_info})
            
            # Ajouter l'ID de requête et le temps de traitement aux en-têtes
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Process-Time"] = str(round(process_time * 1000, 2))
            
            return response
        except Exception as e:
            self.logger.exception(f"Exception non gérée lors du traitement de la requête", 
                                 extra={"data": {"request_id": request_id, "error": str(e)}})
            raise


# Fonction pour logger avec des données structurées
def log_with_data(logger, level: str, message: str, data: Dict[str, Any], 
                 exception: Optional[Exception] = None) -> None:
    """Enregistre un message avec des données structurées.
    
    Args:
        logger: Logger à utiliser
        level: Niveau de log (debug, info, warning, error, critical)
        message: Message principal
        data: Données structurées à inclure dans le log
        exception: Exception à logger (optionnel)
    """
    log_method = getattr(logger, level.lower())
    
    record_dict = {
        "msg": message,
        "data": data
    }
    
    if exception:
        log_method(message, extra=record_dict, exc_info=exception)
    else:
        log_method(message, extra=record_dict)
