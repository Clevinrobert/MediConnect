"""Application configuration settings for Billing Service."""

from typing import List, Union
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    SERVICE_NAME: str = "billing-service"
    VERSION: str = "1.0.0"
    PORT: int = 8007
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Database settings
    DATABASE_URL: str = "mysql+pymysql://mediconnect_user:mediconnect_pass@localhost:3306/mediconnect_db"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_ECHO: bool = False

    # JWT Authentication
    JWT_SECRET_KEY: str = "dev-secret-key-change-in-production-use-strong-secret-key-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Internal Service Authentication
    INTERNAL_SERVICE_KEY: str = "dev-internal-service-key-change-in-production-min32chars"

    # Upstream Services
    APPOINTMENT_SERVICE_URL: str = "http://localhost:8003"
    NOTIFICATION_SERVICE_URL: str = "http://localhost:8005"

    # Payment Provider configuration
    PAYMENT_PROVIDER: str = "mock"  # 'mock', 'stripe', etc.
    PAYMENT_PROVIDER_API_KEY: str = "mock-payment-key"
    PAYMENT_WEBHOOK_SECRET: str = "mock-payment-webhook-secret"

    # CORS
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, list):
            return v
        import json
        return json.loads(v)


settings = Settings()

