"""
Clinical Service Configuration
Pydantic Settings for environment variable loading, validation, and safe defaults.
Enforces canonical CLINICAL_DATABASE_URL, strict credential isolation,
and prohibits silent fallbacks to port 3306 or shared legacy databases.
"""

import os
from pathlib import Path
from typing import Optional, List, Dict, Any
from pydantic import model_validator
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load .env file from service root if present
BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()


class Settings(BaseSettings):
    """Clinical Service Settings."""

    SERVICE_NAME: str = "clinical-service"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "False").strip().lower() in ("true", "1", "yes")
    HOST: str = os.getenv("SERVICE_HOST", "0.0.0.0")
    PORT: int = int(os.getenv("SERVICE_PORT", "8004"))

    # Security & Identity Integration (Shared HMAC-SHA256 Secret)
    SECRET_KEY: str = os.getenv(
        "DJANGO_SECRET_KEY",
        "django-insecure-mediconnect-foundation-key-change-in-production-2026"
    )

    # Inter-Service Microservice URLs
    APPOINTMENT_SERVICE_URL: str = os.getenv("APPOINTMENT_SERVICE_URL", "http://appointment-service:8003")
    NOTIFICATION_SERVICE_URL: str = os.getenv("NOTIFICATION_SERVICE_URL", "http://notification-service:8005")
    PATIENT_PROVIDER_SERVICE_URL: str = os.getenv("PATIENT_PROVIDER_SERVICE_URL", "http://patient-provider-service:8002")

    # Canonical Database URLs
    CLINICAL_DATABASE_URL: Optional[str] = os.getenv("CLINICAL_DATABASE_URL")
    CLINICAL_MIGRATION_DATABASE_URL: Optional[str] = os.getenv("CLINICAL_MIGRATION_DATABASE_URL")
    DATABASE_URL: Optional[str] = os.getenv("DATABASE_URL")

    # Optional individual database components (must be explicitly provided if used)
    DB_HOST: Optional[str] = None
    DB_PORT: Optional[int] = None
    DB_NAME: Optional[str] = None
    DB_USER: Optional[str] = None
    DB_PASSWORD: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def clean_empty_strings(cls, values: Any) -> Any:
        if isinstance(values, dict):
            # Support MYSQL_* environment variables if DB_* not set
            mysql_host = values.get("MYSQL_HOST") or os.getenv("MYSQL_HOST")
            mysql_port = values.get("MYSQL_PORT") or os.getenv("MYSQL_PORT")
            mysql_db = values.get("MYSQL_DATABASE") or os.getenv("MYSQL_DATABASE")
            mysql_user = values.get("MYSQL_USER") or os.getenv("MYSQL_USER")
            mysql_pass = values.get("MYSQL_PASSWORD") or os.getenv("MYSQL_PASSWORD")

            if not values.get("DB_HOST") and mysql_host:
                values["DB_HOST"] = mysql_host
            if not values.get("DB_PORT") and mysql_port:
                values["DB_PORT"] = int(mysql_port) if str(mysql_port).isdigit() else mysql_port
            if not values.get("DB_NAME") and mysql_db:
                values["DB_NAME"] = mysql_db
            if not values.get("DB_USER") and mysql_user:
                values["DB_USER"] = mysql_user
            if not values.get("DB_PASSWORD") and mysql_pass:
                values["DB_PASSWORD"] = mysql_pass

            for k, v in list(values.items()):
                if v == "":
                    values[k] = None
        return values

    # Connection Pool Settings
    DB_CONNECT_TIMEOUT: int = int(os.getenv("DB_CONNECT_TIMEOUT", "5"))
    DB_POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "5"))
    DB_MAX_OVERFLOW: int = int(os.getenv("DB_MAX_OVERFLOW", "10"))
    DB_POOL_TIMEOUT: int = int(os.getenv("DB_POOL_TIMEOUT", "30"))
    DB_POOL_RECYCLE: int = int(os.getenv("DB_POOL_RECYCLE", "1800"))
    DB_POOL_PRE_PING: bool = True
    DB_SSL_CA: Optional[str] = os.getenv("DB_SSL_CA", None)

    # Inter-Service URL for Appointment Service
    APPOINTMENT_SERVICE_URL: str = os.getenv("APPOINTMENT_SERVICE_URL", "http://localhost:8003")

    # Testing / Fallback Mode (Isolated In-Memory SQLite)
    USE_SQLITE_FALLBACK: bool = os.getenv("USE_SQLITE_FALLBACK", "False").strip().lower() in ("true", "1", "yes")
    SQLITE_DB_PATH: Optional[str] = os.getenv("SQLITE_DB_PATH", None)

    # CORS Configuration
    CORS_ORIGINS: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8004,http://127.0.0.1:8004"
    )

    @property
    def cors_origins_list(self) -> List[str]:
        """Parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def database_url(self) -> str:
        """
        Constructs the authoritative SQLAlchemy 2.0 connection URL for application runtime.
        Strictly prohibits silent defaults to port 3306 or the shared legacy 'mediconnect' database.
        """
        if self.USE_SQLITE_FALLBACK:
            path = self.SQLITE_DB_PATH or ":memory:"
            return f"sqlite:///{path}"

        if self.CLINICAL_DATABASE_URL:
            return self.CLINICAL_DATABASE_URL

        if self.DATABASE_URL:
            return self.DATABASE_URL

        if self.DB_HOST and self.DB_PORT and self.DB_NAME and self.DB_USER and self.DB_PASSWORD:
            return (
                f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@"
                f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
            )

        raise ValueError(
            "Missing required database configuration for Clinical Service: "
            "CLINICAL_DATABASE_URL must be specified. "
            "Silent fallback to port 3306 or default shared database is strictly prohibited."
        )

    @property
    def migration_database_url(self) -> str:
        """Returns the migration-specific database URL with DDL privileges."""
        if self.CLINICAL_MIGRATION_DATABASE_URL:
            return self.CLINICAL_MIGRATION_DATABASE_URL
        return self.database_url

    def get_safe_database_info(self) -> Dict[str, Any]:
        """Returns connection metadata without exposing sensitive credentials."""
        if self.USE_SQLITE_FALLBACK:
            return {"engine": "SQLite", "database": self.SQLITE_DB_PATH or ":memory:"}
        try:
            url = self.database_url
            safe_url = url
            if "@" in url and "://" in url:
                proto, rest = url.split("://", 1)
                user_pass, host_db = rest.split("@", 1)
                user = user_pass.split(":", 1)[0]
                safe_url = f"{proto}://{user}:********@{host_db}"
            return {"engine": "MySQL", "url": safe_url}
        except Exception as e:
            return {"engine": "Unconfigured", "error": str(e)}


settings = Settings()
