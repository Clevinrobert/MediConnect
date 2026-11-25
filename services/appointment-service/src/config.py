"""
Appointment Service Configuration
Environment variable parsing and validation via Pydantic Settings.
Enforces canonical APPOINTMENT_DATABASE_URL, strict credential isolation,
and prohibits silent fallbacks to port 3306 or shared legacy databases.
"""

import os
from pathlib import Path
from typing import Optional, List, Dict, Any
from pydantic import model_validator
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load .env if present
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()


class Settings(BaseSettings):
    SERVICE_NAME: str = "appointment-service"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = os.getenv("DEBUG", "False").strip().lower() in ("true", "1", "yes")
    HOST: str = os.getenv("SERVICE_HOST", "0.0.0.0")
    PORT: int = int(os.getenv("SERVICE_PORT", "8003"))

    # Security & Tokens (Verifies HMAC-SHA256 signature using shared DJANGO_SECRET_KEY)
    SECRET_KEY: str = os.getenv(
        "DJANGO_SECRET_KEY",
        "django-insecure-mediconnect-foundation-key-change-in-production-2026"
    )

    # Canonical Database URLs
    APPOINTMENT_DATABASE_URL: Optional[str] = os.getenv("APPOINTMENT_DATABASE_URL")
    APPOINTMENT_MIGRATION_DATABASE_URL: Optional[str] = os.getenv("APPOINTMENT_MIGRATION_DATABASE_URL")
    DATABASE_URL: Optional[str] = os.getenv("DATABASE_URL")

    # Optional individual database components (must be explicitly provided if used)
    DB_HOST: Optional[str] = None
    DB_PORT: Optional[int] = None
    DB_NAME: Optional[str] = None
    DB_USER: Optional[str] = None
    DB_PASSWORD: Optional[str] = None
    DB_SSL_CA: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def clean_empty_strings(cls, values: Any) -> Any:
        if isinstance(values, dict):
            for k, v in list(values.items()):
                if v == "":
                    values[k] = None
        return values

    # Isolated Testing / Fallback Mode
    USE_SQLITE_FALLBACK: bool = os.getenv("USE_SQLITE_FALLBACK", "False").strip().lower() in ("true", "1", "yes")
    SQLITE_DB_PATH: Optional[str] = os.getenv("SQLITE_DB_PATH", None)

    # CORS
    raw_cors: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8080,http://127.0.0.1:8080"
    )

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.raw_cors.split(",") if o.strip()]

    @property
    def database_url(self) -> str:
        """
        Constructs the authoritative SQLAlchemy 2.0 connection URL for application runtime.
        Strictly prohibits silent defaults to port 3306 or the shared legacy 'mediconnect' database.
        """
        if self.USE_SQLITE_FALLBACK:
            path = self.SQLITE_DB_PATH or ":memory:"
            return f"sqlite:///{path}"

        if self.APPOINTMENT_DATABASE_URL:
            return self.APPOINTMENT_DATABASE_URL

        if self.DATABASE_URL:
            return self.DATABASE_URL

        if self.DB_HOST and self.DB_PORT and self.DB_NAME and self.DB_USER and self.DB_PASSWORD:
            return (
                f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@"
                f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
            )

        raise ValueError(
            "Missing required database configuration for Appointment Service: "
            "APPOINTMENT_DATABASE_URL must be specified. "
            "Silent fallback to port 3306 or default shared database is strictly prohibited."
        )

    @property
    def migration_database_url(self) -> str:
        """Returns the migration-specific database URL with DDL privileges."""
        if self.APPOINTMENT_MIGRATION_DATABASE_URL:
            return self.APPOINTMENT_MIGRATION_DATABASE_URL
        return self.database_url

    def get_safe_database_info(self) -> Dict[str, Any]:
        """Returns connection metadata without exposing passwords."""
        if self.USE_SQLITE_FALLBACK:
            return {"engine": "SQLite", "database": self.SQLITE_DB_PATH or ":memory:"}
        try:
            url = self.database_url
            # Redact password from URL if present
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
