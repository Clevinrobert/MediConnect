"""
Telehealth Service FastAPI Application Entrypoint.
Port: 8006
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
from app.db.session import engine

logger = setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info(
        f"Starting {settings.SERVICE_NAME} on port {settings.SERVICE_PORT} (Env: {settings.ENVIRONMENT})"
    )
    yield
    engine.dispose()
    logger.info(f"Stopping {settings.SERVICE_NAME}")


app = FastAPI(
    title=settings.APP_NAME,
    description="MediConnect Autonomous Video Consultation and Telehealth Session Service",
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

# Health probes
app.include_router(health_router)

# Mount API v1
app.include_router(v1_router, prefix="/api/v1")

