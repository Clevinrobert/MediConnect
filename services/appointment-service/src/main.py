"""
MediConnect Appointment Service — FastAPI Application Entry Point
Exposes health diagnostics, CORS, and REST API v1 routers on Port 8003.
"""

from fastapi import FastAPI, status, Response
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import check_db_connection
from .api.v1.router import api_router
from .schemas import HealthResponseSchema, ReadinessResponseSchema

app = FastAPI(
    title="MediConnect Appointment & Scheduling Service",
    description="Independent FastAPI microservice managing doctor availability, schedules, slot generation, atomic bookings, concurrency control, and administrative oversight.",
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# Configure CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API v1 Routes
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["Root"])
def root_info():
    """Service metadata endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.VERSION,
        "status": "operational",
        "docs": "/docs",
        "api_v1": settings.API_V1_STR,
    }


@app.get("/health", response_model=HealthResponseSchema, tags=["Health & Diagnostics"])
def health_check():
    """Kubernetes liveness probe endpoint."""
    return {
        "status": "healthy",
        "service": settings.SERVICE_NAME,
        "version": settings.VERSION,
    }


@app.get("/ready", response_model=ReadinessResponseSchema, tags=["Health & Diagnostics"])
def readiness_check(response: Response):
    """
    Kubernetes readiness probe endpoint.
    Probes active MySQL database connectivity. Returns HTTP 503 if unreachable.
    """
    is_connected, message, metadata = check_db_connection()
    if not is_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "service": settings.SERVICE_NAME,
            "database": {
                "connected": False,
                "error": message,
                "metadata": metadata,
            },
        }

    return {
        "status": "ready",
        "service": settings.SERVICE_NAME,
        "database": {
            "connected": True,
            "message": message,
            "metadata": metadata,
        },
    }

