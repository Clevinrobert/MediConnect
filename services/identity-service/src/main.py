"""
MediConnect Identity Service
Main FastAPI Application Entrypoint
Provides authentication, token issuance, user lifecycle, and RBAC enforcement.
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import init_django

# Initialize Django runtime before loading API routers and models
init_django()

from .api.v1.health import router as health_router
from .api.v1.router import api_v1_router

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("identity-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    Bootstraps standalone Django ORM runtime and verifies dependencies.
    """
    logger.info("Initializing MediConnect Identity Service runtime...")
    try:
        init_django()
        logger.info("Django ORM runtime initialized successfully.")
    except Exception as exc:
        logger.error("Failed to initialize Django ORM: %s", exc)
        raise exc

    yield

    logger.info("MediConnect Identity Service shutting down gracefully.")


# Initialize FastAPI application
app = FastAPI(
    title="MediConnect Identity Service",
    description="Authoritative user authentication, token issuance, and RBAC management microservice.",
    version=settings.VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# Configure CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# Exception handler for domain validation errors
@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    logger.warning("Validation error on %s %s: %s", request.method, request.url.path, str(exc))
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


# Root health checks (for Kubernetes probes at /health and /health/ready)
app.include_router(health_router)

# Versioned API Router at /api/v1
app.include_router(api_v1_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["Root"])
async def root():
    """Service metadata endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.VERSION,
        "status": "online",
        "docs": "/docs" if settings.DEBUG else "disabled",
    }
