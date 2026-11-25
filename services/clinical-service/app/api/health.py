"""
Health and Diagnostics API Endpoints.
Provides Kubernetes-compatible /health (liveness) and /ready (readiness) probes.
"""

from fastapi import APIRouter, Response, status
from app.core.config import settings
from app.db.session import check_db_connection
from app.schemas.health import HealthResponse, ReadinessResponse, DatabaseHealthInfo

router = APIRouter(tags=["Health & Readiness"])


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health_check() -> HealthResponse:
    """
    Kubernetes liveness probe.
    Returns 200 OK if the application process is running.
    """
    return HealthResponse(
        service=settings.SERVICE_NAME,
        status="healthy",
    )


@router.get("/ready", response_model=ReadinessResponse, summary="Readiness check")
def readiness_check(response: Response) -> ReadinessResponse:
    """
    Kubernetes readiness probe.
    Probes active database connection without exposing credentials.
    Returns 200 OK if healthy; returns 503 Service Unavailable if database is unreachable.
    """
    is_connected, message, metadata = check_db_connection()

    db_info = DatabaseHealthInfo(
        connected=is_connected,
        engine=metadata.get("engine", "unknown"),
        host=metadata.get("host"),
        port=metadata.get("port"),
        database=metadata.get("database"),
        error=None if is_connected else message,
    )

    if not is_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            service=settings.SERVICE_NAME,
            status="unhealthy",
            database=db_info,
        )

    return ReadinessResponse(
        service=settings.SERVICE_NAME,
        status="ready",
        database=db_info,
    )

