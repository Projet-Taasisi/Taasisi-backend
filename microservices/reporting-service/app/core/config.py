"""Configuration du service de rapports et statistiques"""

from pydantic_settings import BaseSettings
from typing import Optional, Dict, Any, List
import os
from dotenv import load_dotenv

# Charger les variables d'environnement depuis le fichier .env
load_dotenv()


class Settings(BaseSettings):
    """Paramètres de configuration du service"""

    # Informations de base du service
    SERVICE_NAME: str = "reporting-service"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = "Service de rapports et statistiques pour les écoles secondaires"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    # Base de données
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/ecole_db"
    )

    # API
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8009"))

    # Su00e9curitu00e9
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY", "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7"
    )
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    )

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # URLs des services externes
    USER_SERVICE_URL: str = os.getenv(
        "USER_SERVICE_URL",
        (
            "http://auth-service:8001"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8001"
        ),
    )
    STUDENT_SERVICE_URL: str = os.getenv(
        "STUDENT_SERVICE_URL",
        (
            "http://school-service:8002"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8002"
        ),
    )
    GRADING_SERVICE_URL: str = os.getenv(
        "GRADING_SERVICE_URL",
        (
            "http://evaluation-service:8004"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8004"
        ),
    )
    ATTENDANCE_SERVICE_URL: str = os.getenv(
        "ATTENDANCE_SERVICE_URL",
        (
            "http://attendance-service:8005"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8005"
        ),
    )
    SCHEDULE_SERVICE_URL: str = os.getenv(
        "SCHEDULE_SERVICE_URL",
        (
            "http://schedule-service:8008"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8008"
        ),
    )
    COMMUNICATION_SERVICE_URL: str = os.getenv(
        "COMMUNICATION_SERVICE_URL",
        (
            "http://communication-service:8006"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8006"
        ),
    )
    ACCOUNTING_SERVICE_URL: str = os.getenv(
        "ACCOUNTING_SERVICE_URL",
        (
            "http://comptabilite-service:8007"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8007"
        ),
    )
    GATEWAY_URL: str = os.getenv(
        "GATEWAY_URL",
        (
            "http://gateway:8000"
            if os.getenv("ENVIRONMENT") == "production"
            else "http://localhost:8000"
        ),
    )

    # Cache Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    REPORT_CACHE_EXPIRY: int = int(os.getenv("REPORT_CACHE_EXPIRY", "60"))  # Minutes

    # Types de rapports disponibles
    REPORT_TYPES: List[str] = [
        "performance_classe",  # Performance par classe
        "progression_eleve",  # Progression des u00e9lu00e8ves
        "assiduite",  # Pru00e9sences et absences
        "discipline",  # Incidents disciplinaires
        "charge_travail_enseignant",  # Charge de travail des enseignants
        "comparaison_periodes",  # Comparaison entre pu00e9riodes
        "tendances_annuelles",  # Tendances sur plusieurs annu00e9es
        "financier",  # u00c9tat financier
    ]

    # Pu00e9riodes d'u00e9valuation standard
    PERIODE_TYPES: List[str] = ["TRIMESTRE", "SEMESTRE", "ANNEE"]

    # Niveaux administratifs ayant accu00e8s aux rapports (selon la hiu00e9rarchie en RDC)
    ADMIN_LEVELS: Dict[str, List[str]] = {
        "ROLE_SUPER_ADMIN": ["*"],  # Accu00e8s u00e0 tous les rapports
        "ROLE_ADMIN_ECOLE": ["*"],  # Accu00e8s u00e0 tous les rapports de son u00e9cole
        "ROLE_PREFET": [
            "performance_classe",
            "progression_eleve",
            "assiduite",
            "discipline",
            "charge_travail_enseignant",
            "comparaison_periodes",
            "tendances_annuelles",
            "financier",
        ],
        "ROLE_DIRECTEUR_ETUDES": [
            "performance_classe",
            "progression_eleve",
            "assiduite",
            "charge_travail_enseignant",
            "comparaison_periodes",
            "tendances_annuelles",
        ],
        "ROLE_DIRECTEUR_DISCIPLINE": ["assiduite", "discipline"],
        "ROLE_SECRETAIRE": ["performance_classe", "assiduite", "tendances_annuelles"],
        "ROLE_COMPTABLE": ["financier"],
        "ROLE_TITULAIRE": [
            "performance_classe",
            "progression_eleve",
            "assiduite",
            "discipline",
        ],
        "ROLE_ENSEIGNANT": ["performance_classe", "progression_eleve"],
    }

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Instance des paramu00e8tres
settings = Settings()
