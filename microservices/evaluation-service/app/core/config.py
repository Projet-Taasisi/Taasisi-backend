"""
Configuration centralisée pour le service d'évaluation.
"""
import os
from typing import List
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Configuration globale du service d'évaluation basée sur les variables d'environnement."""

    # Informations sur l'application
    APP_NAME: str = "Service d'Évaluation"
    APP_DESCRIPTION: str = (
        "Service de gestion des évaluations, notes et bulletins scolaires"
    )
    APP_VERSION: str = "0.2.0"

    # Configuration du serveur
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8004"))
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Configuration CORS
    CORS_ORIGINS: List[str] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    ]

    # Configuration de la base de données
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:evaluation_password@localhost:5432/evaluation_db",
    )
    SQL_ECHO: bool = os.getenv("SQL_ECHO", "false").lower() == "true"

    # Configuration de l'authentification
    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY", "votre_cle_secrete_jwt_a_changer_en_production"
    )
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRATION_MINUTES: int = int(os.getenv("JWT_EXPIRATION_MINUTES", "60"))
    AUTH_SERVICE_URL: str = os.getenv("AUTH_SERVICE_URL", "http://localhost:8001")

    # Configuration RabbitMQ pour les notifications
    RABBITMQ_HOST: str = os.getenv("RABBITMQ_HOST", "localhost")
    RABBITMQ_PORT: int = int(os.getenv("RABBITMQ_PORT", "5672"))
    RABBITMQ_USER: str = os.getenv("RABBITMQ_USER", "guest")
    RABBITMQ_PASS: str = os.getenv("RABBITMQ_PASS", "guest")
    RABBITMQ_EXCHANGE: str = os.getenv("RABBITMQ_EXCHANGE", "ecole_events")
    RABBITMQ_QUEUE: str = os.getenv("RABBITMQ_QUEUE", "evaluation_queue")

    # Configuration spécifique au service d'évaluation
    AUTORISER_MODIFICATION_POST_CLOTURE: bool = os.getenv(
        "AUTORISER_MODIFICATION_POST_CLOTURE", "false"
    ).lower() == "true"
    # 15% de baisse
    SEUIL_BAISSE_PERFORMANCE: float = float(
        os.getenv("SEUIL_BAISSE_PERFORMANCE", "0.15")
    )

    # Paramètres pour les rappels d'échéance
    # 8h du matin
    RAPPEL_ECHEANCE_HEURE: int = int(os.getenv("RAPPEL_ECHEANCE_HEURE", "8"))
    RAPPEL_ECHEANCE_MINUTE: int = int(os.getenv("RAPPEL_ECHEANCE_MINUTE", "0"))

    # URL des services externes
    COMPTABILITE_SERVICE_URL: str = os.getenv(
        "COMPTABILITE_SERVICE_URL", "http://localhost:8006"
    )
    COMMUNICATION_SERVICE_URL: str = os.getenv(
        "COMMUNICATION_SERVICE_URL", "http://localhost:8007"
    )

    class Config:
        """Configuration de Pydantic."""

        env_file = ".env"
        case_sensitive = True


# Instance singleton des paramètres
settings = Settings()
