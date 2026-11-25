"""
MediConnect Clinical Service — FastAPI Application Entry Point
Exposes health diagnostics, CORS, and REST API v1 routes on Port 8004.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.db.session import engine
from app.api.health import router as health_router
from app.api.v1.router import api_v1_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan management.
    Controls startup verification and graceful shutdown without automatic schema mutations.
    """
    # Startup phase
    setup_logging()
    logger.info(f"Starting {settings.SERVICE_NAME} v{settings.VERSION} on port {settings.PORT}...")
    logger.info(f"Environment: {settings.ENVIRONMENT}, Debug: {settings.DEBUG}")

    yield

    # Shutdown phase
    logger.info(f"Shutting down {settings.SERVICE_NAME}...")
    engine.dispose()
    logger.info("Database connection engine disposed cleanly.")


app = FastAPI(
    title="MediConnect Clinical Service",
    description="Independent FastAPI microservice managing clinical consultations, encounters, electronic prescriptions, medical documents, and clinical audit records.",
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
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

# Mount Health and Readiness Probes at root and v1 prefixes
app.include_router(health_router)
app.include_router(health_router, prefix=settings.API_V1_STR)

# Mount Clinical API v1 Routes
app.include_router(api_v1_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["Root"])
def root_info() -> dict:
    """Service metadata endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.VERSION,
        "status": "operational",
        "port": settings.PORT,
        "docs": "/docs",
        "api_v1": settings.API_V1_STR,
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Global fallback exception handler to return uniform error responses."""
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal Server Error",
            "message": "An unexpected error occurred. Please contact the system administrator.",
        },
    )

