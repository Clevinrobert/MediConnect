"""
Appointment Service HTTP Client
Handles inter-service status synchronization from Clinical Service to Appointment Service (Port 8003).
Enforces timeouts, retries with exponential backoff, authentication, and graceful degradation.
"""

import time
import httpx
from typing import Dict, Any, Optional
from app.core.config import settings
from app.core.logging import logger


class AppointmentServiceClient:
    """Inter-service HTTP client for synchronizing appointment status transitions."""

    def __init__(self, base_url: Optional[str] = None, internal_key: Optional[str] = None):
        default_url = getattr(settings, "APPOINTMENT_SERVICE_URL", "http://localhost:8003")
        self.base_url = (base_url or default_url).rstrip("/")
        self.internal_key = internal_key or settings.SECRET_KEY
        self.connect_timeout = 1.0
        self.read_timeout = 2.0
        self.max_retries = 3

    def get_appointment(self, appointment_id: int) -> Optional[Dict[str, Any]]:
        """
        Retrieves appointment details from Appointment Service internal endpoint:
        GET /api/v1/internal/appointments/{appointment_id}
        """
        endpoint = f"{self.base_url}/api/v1/internal/appointments/{appointment_id}"
        headers = {
            "X-Internal-Service-Key": self.internal_key,
            "Accept": "application/json",
            "User-Agent": "MediConnect-ClinicalService/1.0",
        }
        timeout = httpx.Timeout(connect=self.connect_timeout, read=self.read_timeout, write=self.read_timeout, pool=2.0)

        for attempt in range(1, self.max_retries + 1):
            try:
                with httpx.Client(timeout=timeout) as client:
                    response = client.get(endpoint, headers=headers)
                    if response.status_code == 200:
                        return response.json()
                    if response.status_code == 404:
                        return None
                    if 400 <= response.status_code < 500:
                        logger.warning(f"Appointment Service rejected query: {response.status_code} - {response.text}")
                        return None
                    logger.warning(f"Appointment Service 5xx (attempt {attempt}/{self.max_retries}): {response.status_code}")
            except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as exc:
                logger.warning(f"Appointment Service connection error (attempt {attempt}/{self.max_retries}): {exc}")

            if attempt < self.max_retries:
                time.sleep(0.1 * (2 ** (attempt - 1)))

        logger.error(f"Failed to fetch appointment {appointment_id} after {self.max_retries} attempts.")
        return None

    def sync_clinical_status(
        self,
        appointment_id: int,
        status: str,
        doctor_id: int,
        consultation_id: int,
    ) -> Dict[str, Any]:
        """
        Calls Appointment Service internal endpoint:
        POST /api/v1/internal/appointments/{appointment_id}/clinical-status
        """
        endpoint = f"{self.base_url}/api/v1/internal/appointments/{appointment_id}/clinical-status"
        headers = {
            "X-Internal-Service-Key": self.internal_key,
            "Content-Type": "application/json",
            "User-Agent": "MediConnect-ClinicalService/1.0",
        }
        payload = {
            "status": status,
            "doctor_id": doctor_id,
            "consultation_id": consultation_id,
        }

        timeout = httpx.Timeout(connect=self.connect_timeout, read=self.read_timeout, write=self.read_timeout, pool=2.0)

        for attempt in range(1, self.max_retries + 1):
            try:
                with httpx.Client(timeout=timeout) as client:
                    response = client.post(endpoint, json=payload, headers=headers)

                    if response.status_code in (200, 204):
                        return {
                            "synced": True,
                            "status_code": response.status_code,
                            "appointment_id": appointment_id,
                            "status": status,
                            "error": None,
                        }

                    # If client error (400/403/404/409), do not retry indefinitely
                    if 400 <= response.status_code < 500:
                        err_msg = f"Appointment Service rejected status transition: HTTP {response.status_code} - {response.text}"
                        logger.warning(err_msg)
                        return {
                            "synced": False,
                            "status_code": response.status_code,
                            "appointment_id": appointment_id,
                            "status": status,
                            "error": err_msg,
                        }

                    # Server error 5xx, retry with backoff
                    logger.warning(f"Appointment Service 5xx (attempt {attempt}/{self.max_retries}): {response.status_code}")

            except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as exc:
                logger.warning(f"Appointment Service connection error (attempt {attempt}/{self.max_retries}): {exc}")

            if attempt < self.max_retries:
                time.sleep(0.1 * (2 ** (attempt - 1)))

        # Graceful degradation: log sync failure and return pending status
        logger.error(
            f"Failed to synchronize appointment {appointment_id} status to '{status}' after {self.max_retries} attempts. "
            "Encounter recorded; scheduling reconciliation pending."
        )
        return {
            "synced": False,
            "status_code": 503,
            "appointment_id": appointment_id,
            "status": status,
            "error": "Appointment Service unavailable or timed out.",
        }


# Global client instance
appointment_client = AppointmentServiceClient()

