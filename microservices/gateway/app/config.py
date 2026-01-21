"""
Configuration settings for the API Gateway
"""

import os
from typing import List, Dict, Any, Optional

from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Diagnostic logs
print(f"DEBUG: ENVIRONMENT={os.getenv('ENVIRONMENT')}")
print(f"DEBUG: REDIS_URL={os.getenv('REDIS_URL')}")
print(f"DEBUG: REDIS_URL from settings property will be checked...")


class Settings(BaseSettings):
    """API Gateway settings"""

    # Basic configuration
    APP_NAME: str = "École - API Gateway"
    API_VERSION: str = "1.0.0"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "true").lower() == "true"
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Runtime attributes (set during application execution)
    REDIS_CLIENT: Optional[Any] = None

    # JWT configuration
    JWT_SECRET: str = os.getenv("JWT_SECRET_KEY", "your_jwt_secret_here")
    JWT_ALGORITHM: str = "HS256"

    # Service Registry
    AUTH_SERVICE_URL: str = os.getenv(
        "AUTH_SERVICE_URL",
        (
            "http://localhost:8001"
            if ENVIRONMENT == "development"
            else "http://auth-service:8001"
        ),
    )
    SCHOOL_SERVICE_URL: str = os.getenv(
        "SCHOOL_SERVICE_URL",
        (
            "http://localhost:8002"
            if ENVIRONMENT == "development"
            else "http://school-service:8002"
        ),
    )
    EVALUATION_SERVICE_URL: str = os.getenv(
        "EVALUATION_SERVICE_URL",
        (
            "http://localhost:8004"
            if ENVIRONMENT == "development"
            else "http://evaluation-service:8004"
        ),
    )
    ACADEMIC_SERVICE_URL: str = os.getenv(
        "ACADEMIC_SERVICE_URL",
        (
            "http://localhost:8004"
            if ENVIRONMENT == "development"
            else "http://academic-service:8004"
        ),
    )
    COMMUNICATION_SERVICE_URL: str = os.getenv(
        "COMMUNICATION_SERVICE_URL",
        (
            "http://localhost:8006"
            if ENVIRONMENT == "development"
            else "http://communication-service:8006"
        ),
    )
    ACCOUNTING_SERVICE_URL: str = os.getenv(
        "ACCOUNTING_SERVICE_URL",
        (
            "http://localhost:8007"
            if ENVIRONMENT == "development"
            else "http://comptabilite-service:8007"
        ),
    )
    SCHEDULE_SERVICE_URL: str = os.getenv(
        "SCHEDULE_SERVICE_URL",
        (
            "http://localhost:8008"
            if ENVIRONMENT == "development"
            else "http://schedule-service:8008"
        ),
    )
    REPORTING_SERVICE_URL: str = os.getenv(
        "REPORTING_SERVICE_URL",
        (
            "http://localhost:8009"
            if ENVIRONMENT == "development"
            else "http://reporting-service:8009"
        ),
    )

    # CORS
    CORS_ORIGINS: List[str] = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")

    # Rate limiting
    RATE_LIMIT_ENABLED: bool = os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true"
    RATE_LIMIT_DEFAULT: str = os.getenv("RATE_LIMIT_DEFAULT", "100/minute")
    RATE_LIMIT_AUTH: str = os.getenv("RATE_LIMIT_AUTH", "20/minute")

    # Cache settings
    CACHE_ENABLED: bool = os.getenv("CACHE_ENABLED", "true").lower() == "true"
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Monitoring
    ENABLE_METRICS: bool = os.getenv("ENABLE_METRICS", "true").lower() == "true"

    # Logging settings
    LOG_REQUEST_BODY: bool = os.getenv("LOG_REQUEST_BODY", "false").lower() == "true"
    MAX_BODY_LOG_SIZE: int = int(os.getenv("MAX_BODY_LOG_SIZE", "1024"))
    ENABLE_AUDIT_LOG: bool = os.getenv("ENABLE_AUDIT_LOG", "true").lower() == "true"
    LOG_FILE_PATH: str = os.getenv("LOG_FILE_PATH", "gateway.log")

    # Security settings
    TRUSTED_HOSTS: List[str] = os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(
        ","
    )
    PROXY_HEADERS: bool = os.getenv("PROXY_HEADERS", "false").lower() == "true"

    # Request timeouts
    DEFAULT_TIMEOUT: float = 30.0
    AUTH_TIMEOUT: float = 5.0

    @property
    def SERVICE_REGISTRY(self) -> Dict[str, str]:
        return {
            "auth": self.AUTH_SERVICE_URL,
            "school": self.SCHOOL_SERVICE_URL,
            "evaluation": self.EVALUATION_SERVICE_URL,
            "academic": self.ACADEMIC_SERVICE_URL,
            "communication": self.COMMUNICATION_SERVICE_URL,
            "accounting": self.ACCOUNTING_SERVICE_URL,
            "schedule": self.SCHEDULE_SERVICE_URL,
            "reporting": self.REPORTING_SERVICE_URL,
            "monitoring": self.REPORTING_SERVICE_URL,  # Alias pour faciliter l'intégration
        }

    @property
    def PUBLIC_SERVICES(self) -> Dict[str, Dict[str, Any]]:
        return {
            "auth": {
                "name": "Authentication Service",
                "description": "Handles user authentication and authorization",
            },
            "school": {
                "name": "School Management Service",
                "description": "Manages school structure, classes, and personnel",
            },
            "evaluation": {
                "name": "Evaluation Service",
                "description": "Manages grades, assessments, and academic reports",
            },
            "academic": {
                "name": "Academic Management Service",
                "description": "Manages courses, schedules, and curriculum planning",
            },
            "communication": {
                "name": "Communication Service",
                "description": "Handles messaging, notifications, and announcements",
            },
            "accounting": {
                "name": "Accounting Service",
                "description": "Manages school finances, fees, and payments",
            },
            "schedule": {
                "name": "School Calendar Service",
                "description": "Manages school calendar, academic years, periods, and holidays",
            },
            "reporting": {
                "name": "Reporting Service",
                "description": "Generates comprehensive reports, analytics, and statistics for all school operations",
            },
        }

    @property
    def SERVICE_ENDPOINTS(self) -> Dict[str, Dict[str, Any]]:
        endpoints = {}
        for service_key, service_info in self.PUBLIC_SERVICES.items():
            endpoints[service_key] = {**service_info, "endpoint": f"/api/{service_key}"}
        return endpoints

    class Config:
        env_file = ".env"
        case_sensitive = True


# Instantiate settings
settings = Settings()
