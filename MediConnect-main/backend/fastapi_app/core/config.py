"""
FastAPI Core Configuration
Loads application settings and environment variables.
"""

import os
from pathlib import Path
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Path resolution
CURRENT_DIR = Path(__file__).resolve().parent
FASTAPI_DIR = CURRENT_DIR.parent
BACKEND_DIR = FASTAPI_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load environment configuration
ENV_FILE = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(ENV_FILE)
else:
    load_dotenv()


class Settings(BaseSettings):
    PROJECT_NAME: str = "MediConnect API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = os.getenv("FASTAPI_DEBUG", "True").strip().lower() in ("true", "1", "yes")
    HOST: str = os.getenv("FASTAPI_HOST", "127.0.0.1")
    PORT: int = int(os.getenv("FASTAPI_PORT", "8000"))
    
    SECRET_KEY: str = os.getenv("DJANGO_SECRET_KEY", "mediconnect-foundation-insecure-secret-key-2026")
    
    # CORS
    raw_cors: str = os.getenv("FASTAPI_CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8080,http://127.0.0.1:8080")
    
    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.raw_cors.split(",") if o.strip()]


settings = Settings()

