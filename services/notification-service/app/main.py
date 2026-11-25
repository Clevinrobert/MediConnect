"""
Notification Service FastAPI Application Entrypoint.
Port: 8005
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.logging import setup_logging
from app.core.exceptions import register_exception_handlers
from app.api.health import router as health_router
from app.api.v1.router import router as v1_router
from app.workers.notification_worker import start_worker, stop_worker
from app.db.session import engine

# Initialize structured logging
logger = setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Lifespan context manager for startup and shutdown events."""
    logger.info(
        f"Starting {settings.SERVICE_NAME} on port {settings.SERVICE_PORT} (Env: {settings.ENVIRONMENT})"
    )

    # Start background delivery retry worker if enabled
    start_worker()

    yield

    # Shutdown background worker gracefully
    await stop_worker()

    engine.dispose()
    logger.info(f"Stopping {settings.SERVICE_NAME}")


app = FastAPI(
    title=settings.APP_NAME,
    description="FastAPI Microservice for In-App Notifications, Multi-Channel Delivery (Email, SMS, WhatsApp), Preferences, and Templates",
    version="1.0.0",
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    openapi_url="/openapi.json" if settings.ENVIRONMENT != "production" else None,
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception handlers
register_exception_handlers(app)

# Mount Health router
app.include_router(health_router)

# Mount API v1 router
app.include_router(v1_router, prefix="/api/v1")
