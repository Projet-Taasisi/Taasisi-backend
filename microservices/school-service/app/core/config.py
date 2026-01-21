import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Charge et valide les variables d'environnement."""

    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "postgresql://user:password@localhost/school_db"
    )
    TEST_DATABASE_URL: str = os.getenv(
        "TEST_DATABASE_URL", "postgresql://user:password@localhost/school_db_test"
    )

    # Redis
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # CORS
    _cors_origins_str = os.getenv("CORS_ORIGINS", "*")
    CORS_ORIGINS: list[str] = _cors_origins_str.split(",")

    # JWT
    SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "votre_cle_secrete_jwt_a_changer_en_production")
    ALGORITHM: str = "HS256"
    _expire_minutes_str = os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(_expire_minutes_str)


settings = Settings()
