"""
Health & Readiness Probes
Used by Kubernetes liveness and readiness probes.
"""

from datetime import datetime, timezone
from fastapi import APIRouter, status, Response

from ...config import settings
from ...database import check_db_connection
from ...schemas import HealthResponse, ReadinessResponse, DatabaseStatus

router = APIRouter(tags=["Health & Probes"])


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
def health_check():
    """
    Kubernetes liveness probe.
    Returns 200 OK if the process is responsive.
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(timezone.utc).isoformat(),
        service=settings.SERVICE_NAME,
        version=settings.VERSION,
    )


@router.get("/health/ready", response_model=ReadinessResponse, summary="Readiness probe")
def readiness_check(response: Response):
    """
    Kubernetes readiness probe.
    Verifies that database connectivity is established and responsive.
    Returns 200 if connected, 503 if disconnected.
    """
    is_connected, message, db_meta = check_db_connection()

    if not is_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if is_connected else "unhealthy",
        timestamp=datetime.now(timezone.utc).isoformat(),
        service=settings.SERVICE_NAME,
        database=DatabaseStatus(
            connected=is_connected,
            engine=db_meta.get("engine", "MySQL"),
            host=str(db_meta.get("host", "127.0.0.1")),
            port=int(db_meta.get("port", 3306)),
            database=str(db_meta.get("database", "mediconnect")),
            message=message,
        ),
    )
