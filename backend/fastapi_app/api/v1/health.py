"""
Health & Readiness API Endpoints
Provides system status and database readiness checks.
"""

from datetime import datetime, timezone
from fastapi import APIRouter, status, Response
from schemas.common import HealthResponse, ReadinessResponse, DatabaseStatus
from shared.database.connection import check_db_connection

router = APIRouter(prefix="/health", tags=["Health & Monitoring"])


@router.get("", response_model=HealthResponse, summary="Application Health Check")
async def health_check():
    """
    Returns application health status.
    Indicates that the FastAPI service is alive and accepting traffic.
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(timezone.utc).isoformat(),
        version="1.0.0"
    )


@router.get("/ready", response_model=ReadinessResponse, summary="Database Readiness Check")
async def readiness_check(response: Response):
    """
    Checks database connectivity and application readiness.
    Executes a direct validation against the shared database.
    """
    is_connected, message, meta = check_db_connection()
    status_str = "ready" if is_connected else "not_ready"

    if not is_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    db_status = DatabaseStatus(
        connected=is_connected,
        engine=meta.get("engine", "MySQL"),
        host=meta.get("host", "127.0.0.1"),
        port=meta.get("port", 3306),
        database=meta.get("database", "mediconnect"),
        message=message
    )

    return ReadinessResponse(
        status=status_str,
        timestamp=datetime.now(timezone.utc).isoformat(),
        database=db_status
    )

