"""
Appointment Service HTTP Client for Telehealth Service.
Validates appointment existence, doctor assignment, and status without owning appointments.
"""

import httpx
from typing import Optional, Dict, Any
from app.core.config import settings
from app.core.logging import logger


class AppointmentServiceClient:
    """Inter-service client for querying appointment details."""

    def __init__(self, base_url: Optional[str] = None, internal_key: Optional[str] = None):
        self.base_url = (base_url or settings.APPOINTMENT_SERVICE_URL).rstrip("/")
        self.internal_key = internal_key or settings.internal_key
        self.timeout = httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=3.0)

    async def get_appointment(self, appointment_id: int) -> Optional[Dict[str, Any]]:
        """
        Query Appointment Service internal endpoint:
        GET /api/v1/internal/appointments/{appointment_id}
        """
        endpoint = f"{self.base_url}/api/v1/internal/appointments/{appointment_id}"
        headers = {
            "X-Internal-Service-Key": self.internal_key,
            "User-Agent": "MediConnect-TelehealthService/1.0",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(endpoint, headers=headers)
                if resp.status_code == 200:
                    return resp.json()
                elif resp.status_code == 404:
                    logger.warning(f"Appointment {appointment_id} not found in Appointment Service")
                    return None
                else:
                    logger.error(f"Appointment Service returned HTTP {resp.status_code}: {resp.text}")
                    return None
        except Exception as exc:
            logger.error(f"Failed to reach Appointment Service for appt {appointment_id}: {type(exc).__name__}")
            return None

