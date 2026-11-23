"""
Appointment Service Configuration
Environment variable parsing and validation via Pydantic Settings.
"""

import os
from pathlib import Path
from typing import Optional, List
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

    # Database Configuration (MySQL 8.4) with dual DB_* / MYSQL_* variable support
    DB_HOST: str = os.getenv("DB_HOST") or os.getenv("MYSQL_HOST", "mysql-service")
    DB_PORT: int = int(os.getenv("DB_PORT") or os.getenv("MYSQL_PORT", "3306"))
    DB_NAME: str = os.getenv("DB_NAME") or os.getenv("MYSQL_DATABASE", "mediconnect")
    DB_USER: str = os.getenv("DB_USER") or os.getenv("MYSQL_USER", "mediconnect_appointment_user")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD") or os.getenv("MYSQL_PASSWORD", "SecureAppointmentMicroservicePassword2026!")
    DB_SSL_CA: Optional[str] = os.getenv("DB_SSL_CA", None)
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
        """Constructs SQLAlchemy 2.0 connection URL."""
        if self.USE_SQLITE_FALLBACK:
            path = self.SQLITE_DB_PATH or ":memory:"
            return f"sqlite:///{path}"
        return f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"


settings = Settings()

