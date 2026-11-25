"""
Health and Readiness Probes for Telehealth Service.
"""

from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Dict, Any
from app.db.session import check_db_connection

router = APIRouter(tags=["Health & Readiness"])


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str


@router.get("/health", response_model=HealthResponse)
def health_probe():
    return {
        "status": "ok",
        "service": "telehealth-service",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
def readiness_probe():
    is_connected, msg, safe_meta = check_db_connection()
    if not is_connected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "not_ready",
                "service": "telehealth-service",
                "database": {"connected": False, "message": msg},
            },
        )
    return {
        "status": "ready",
        "service": "telehealth-service",
        "database": {
            "connected": True,
            "message": msg,
            "info": safe_meta,
        },
    }

