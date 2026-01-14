"""
Configuration centralisée pour le service d'authentification.

Ce module définit les variables de configuration pour le service,
chargées depuis les variables d'environnement ou un fichier .env.
"""

import os
from typing import List

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Configuration globale du service d'authentification.

    Les valeurs par défaut peuvent être remplacées par des variables d'environnement.
    """

    # Informations sur l'application
    PROJECT_NAME: str = "Auth Service"
    PROJECT_DESCRIPTION: str = "Service d'authentification pour le projet École"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"
    API_V1_STR: str = "/api/v1"

    # Configuration du serveur
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8001"))
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    DOCS_URL: str = "/docs"
    REDOC_URL: str = "/redoc"

    # Configuration CORS - Inclut les ports de développement frontend
    CORS_ORIGINS: List[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://localhost:5173,http://localhost:5174,http://localhost:8080",
        ).split(",")
    ]

    # Configuration de la base de données
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        ("postgresql+asyncpg://postgres:auth_password@localhost:5432/auth_db"),
    )

    # Paramètres de logging SQL
    SQL_ECHO: bool = os.getenv("SQL_ECHO", "false").lower() == "true"
    SQL_ECHO_POOL: bool = os.getenv("SQL_ECHO_POOL", "false").lower() == "true"

    # Configuration tenant
    DEFAULT_TENANT_ID: str = os.getenv("DEFAULT_TENANT_ID", "public")

    # Configuration de l'authentification
    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY",
        "votre_cle_secrete_jwt_a_changer_en_production",
    )
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRATION_MINUTES: int = int(os.getenv("JWT_EXPIRATION_MINUTES", "60"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

    # Configuration Firebase
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "")
    GOOGLE_APPLICATION_CREDENTIALS: str = os.getenv(
        "GOOGLE_APPLICATION_CREDENTIALS", ""
    )

    # Configuration Redis pour le cache et les OTP
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    REDIS_PREFIX: str = os.getenv("REDIS_PREFIX", "auth_")

    # Configuration RabbitMQ
    RABBITMQ_URL: str = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    RABBITMQ_HOST: str = os.getenv("RABBITMQ_HOST", "localhost")
    RABBITMQ_PORT: int = int(os.getenv("RABBITMQ_PORT", "5672"))
    RABBITMQ_USER: str = os.getenv("RABBITMQ_USER", "guest")
    RABBITMQ_PASS: str = os.getenv("RABBITMQ_PASS", "guest")
    RABBITMQ_VHOST: str = os.getenv("RABBITMQ_VHOST", "/")
    RABBITMQ_EXCHANGE: str = os.getenv("RABBITMQ_EXCHANGE", "ecole")

    # Configuration monitoring
    ENABLE_METRICS: bool = os.getenv("ENABLE_METRICS", "true").lower() == "true"
    METRICS_PATH: str = "/metrics"

    # URLs des autres services
    GATEWAY_URL: str = os.getenv("GATEWAY_URL", "http://localhost:8000")
    SCHOOL_SERVICE_URL: str = os.getenv("SCHOOL_SERVICE_URL", "http://localhost:8002")
    ACADEMIC_SERVICE_URL: str = os.getenv(
        "ACADEMIC_SERVICE_URL", "http://localhost:8003"
    )
    EVALUATION_SERVICE_URL: str = os.getenv(
        "EVALUATION_SERVICE_URL", "http://localhost:8004"
    )
    ATTENDANCE_SERVICE_URL: str = os.getenv(
        "ATTENDANCE_SERVICE_URL", "http://localhost:8005"
    )
    DISCIPLINE_SERVICE_URL: str = os.getenv(
        "DISCIPLINE_SERVICE_URL", "http://localhost:8006"
    )
    COMMUNICATION_SERVICE_URL: str = os.getenv(
        "COMMUNICATION_SERVICE_URL", "http://localhost:8007"
    )
    COMPTABILITE_SERVICE_URL: str = os.getenv(
        "COMPTABILITE_SERVICE_URL", "http://localhost:8008"
    )
    REPORTING_SERVICE_URL: str = os.getenv(
        "REPORTING_SERVICE_URL", "http://localhost:8009"
    )
    SCHEDULE_SERVICE_URL: str = os.getenv(
        "SCHEDULE_SERVICE_URL", "http://localhost:8010"
    )

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"  # Ignore extra environment variables


# Instance singleton des paramètres
settings = Settings()
