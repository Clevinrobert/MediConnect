"""
Application Configuration for Telehealth Service.
Supports dual-convention database variables, meeting provider credentials,
and safe metadata inspection.
Port: 8006
"""

import os
from typing import List, Dict, Any, Optional
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for Telehealth Service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Service Runtime
    APP_NAME: str = "MediConnect Telehealth Service"
    SERVICE_NAME: str = "telehealth-service"
    SERVICE_PORT: int = Field(default=8006, validation_alias="PORT")
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    ALLOWED_HOSTS: str = "*"
    CORS_ORIGINS: Any = ["*"]

    # Database Configuration (Primary Convention: DB_*)
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_NAME: str = "mediconnect"
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_CONNECT_TIMEOUT: int = 5
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_PRE_PING: bool = True
    DB_SSL_CA: Optional[str] = None

    # Database Fallback Convention (MYSQL_*)
    MYSQL_HOST: Optional[str] = None
    MYSQL_TCP_PORT: Optional[int] = None
    MYSQL_DATABASE: Optional[str] = None
    MYSQL_USER: Optional[str] = None
    MYSQL_PASSWORD: Optional[str] = None

    # SQLite Test Fallback
    USE_SQLITE_FALLBACK: bool = False
    SQLITE_DB_PATH: str = ":memory:"

    # Security & Token Verification (Identity Service interoperability)
    DJANGO_SECRET_KEY: str = "default-insecure-dev-secret-key-change-in-prod"
    INTERNAL_SERVICE_KEY: Optional[str] = None
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Cross-Service HTTP Endpoints
    IDENTITY_SERVICE_URL: str = "http://localhost:8001"
    PATIENT_PROVIDER_SERVICE_URL: str = "http://localhost:8002"
    APPOINTMENT_SERVICE_URL: str = "http://localhost:8003"
    CLINICAL_SERVICE_URL: str = "http://localhost:8004"
    NOTIFICATION_SERVICE_URL: str = "http://localhost:8005"

    # Video Meeting Provider Configuration
    MEETING_PROVIDER: str = "mock"  # mock, webrtc, twilio_video, external
    MOCK_MEETING_BASE_URL: str = "https://meet.mediconnect.local"
    PROVIDER_API_KEY: str = "mock-telehealth-key"
    PROVIDER_API_SECRET: str = "mock-telehealth-secret"
    WEBHOOK_SECRET: str = "mock-webhook-secret-2026"
    PARTICIPANT_TOKEN_TTL_MINUTES: int = 120

    @model_validator(mode="before")
    @classmethod
    def resolve_environment_conventions(cls, data: Any) -> Any:
        """Dynamically resolves dual conventions and environment variables."""
        if isinstance(data, dict):
            if "DB_HOST" not in data and os.getenv("MYSQL_HOST"):
                data["DB_HOST"] = os.getenv("MYSQL_HOST")
            if "DB_PORT" not in data and os.getenv("MYSQL_TCP_PORT"):
                try:
                    data["DB_PORT"] = int(os.getenv("MYSQL_TCP_PORT", "3306"))
                except ValueError:
                    pass
            if "DB_NAME" not in data and os.getenv("MYSQL_DATABASE"):
                data["DB_NAME"] = os.getenv("MYSQL_DATABASE")
            if "DB_USER" not in data and os.getenv("MYSQL_USER"):
                data["DB_USER"] = os.getenv("MYSQL_USER")
            if "DB_PASSWORD" not in data and os.getenv("MYSQL_PASSWORD"):
                data["DB_PASSWORD"] = os.getenv("MYSQL_PASSWORD")

            # Fallback for INTERNAL_SERVICE_KEY
            if not data.get("INTERNAL_SERVICE_KEY"):
                data["INTERNAL_SERVICE_KEY"] = data.get("DJANGO_SECRET_KEY") or os.getenv("DJANGO_SECRET_KEY")

            # Parse CORS_ORIGINS if string
            cors = data.get("CORS_ORIGINS", os.getenv("CORS_ORIGINS", "*"))
            if isinstance(cors, str):
                if cors.strip() == "*":
                    data["CORS_ORIGINS"] = ["*"]
                else:
                    data["CORS_ORIGINS"] = [orig.strip() for orig in cors.split(",") if orig.strip()]

        return data

    @property
    def IS_TESTING(self) -> bool:
        return self.ENVIRONMENT.lower() in ("test", "testing") or self.USE_SQLITE_FALLBACK

    @property
    def SECRET_KEY(self) -> str:
        return self.DJANGO_SECRET_KEY

    @property
    def internal_key(self) -> str:
        return self.INTERNAL_SERVICE_KEY or self.DJANGO_SECRET_KEY

    @property
    def cors_origins_list(self) -> List[str]:
        if isinstance(self.CORS_ORIGINS, list):
            return self.CORS_ORIGINS
        if isinstance(self.CORS_ORIGINS, str):
            if self.CORS_ORIGINS.strip() == "*":
                return ["*"]
            return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        return ["*"]

    @property
    def database_url(self) -> str:
        if self.USE_SQLITE_FALLBACK:
            return f"sqlite:///{self.SQLITE_DB_PATH}"

        password_part = f":{self.DB_PASSWORD}" if self.DB_PASSWORD else ""
        return f"mysql+pymysql://{self.DB_USER}{password_part}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"

    @property
    def masked_db_url(self) -> str:
        if self.USE_SQLITE_FALLBACK:
            return f"sqlite:///{self.SQLITE_DB_PATH}"
        return f"mysql+pymysql://{self.DB_USER}:***@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    def get_safe_database_info(self) -> Dict[str, Any]:
        if self.USE_SQLITE_FALLBACK:
            return {
                "engine": "SQLite",
                "database": self.SQLITE_DB_PATH,
                "mode": "in-memory-isolated" if self.SQLITE_DB_PATH == ":memory:" else "file",
            }
        return {
            "engine": "MySQL",
            "host": self.DB_HOST,
            "port": self.DB_PORT,
            "database": self.DB_NAME,
            "user": self.DB_USER,
            "pool_size": self.DB_POOL_SIZE,
        }


settings = Settings()

