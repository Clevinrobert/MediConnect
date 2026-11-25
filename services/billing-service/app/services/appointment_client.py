"""HTTP client for Appointment Service integration."""

from typing import Optional, Dict, Any
import httpx
from app.core.config import settings
from app.core.logging import logger


class AppointmentServiceClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 5.0):
        self.base_url = (base_url or settings.APPOINTMENT_SERVICE_URL).rstrip("/")
        self.timeout = timeout
        self.internal_key = settings.INTERNAL_SERVICE_KEY

    async def get_appointment(self, appointment_id: int) -> Optional[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/internal/appointments/{appointment_id}"
        headers = {"X-Internal-Service-Key": self.internal_key}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(url, headers=headers)
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 404:
                    logger.warning(f"Appointment {appointment_id} not found in Appointment Service")
                    return None
                else:
                    logger.error(f"Appointment Service returned status {response.status_code}")
                    return None
        except httpx.RequestError as e:
            logger.warning(f"Failed to communicate with Appointment Service: {str(e)}")
            return None

