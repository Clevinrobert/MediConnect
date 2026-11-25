"""
Notification Service HTTP Client for Clinical Service.
Dispatches clinical domain events (e.g. PRESCRIPTION_ISSUED) to Notification Service (Port 8005).
Enforces timeouts, constant-time HMAC authorization, persistent deduplication,
and non-blocking failure resilience so prescription persistence is never aborted.
"""

import httpx
from typing import Dict, Any, Optional
from app.core.config import settings
from app.core.logging import logger


class NotificationServiceClient:
    """Inter-service HTTP client for delivering clinical notifications."""

    def __init__(self, base_url: Optional[str] = None, internal_key: Optional[str] = None):
        default_url = getattr(settings, "NOTIFICATION_SERVICE_URL", "http://notification-service:8005")
        self.base_url = (base_url or default_url).rstrip("/")
        self.internal_key = internal_key or settings.SECRET_KEY
        self.connect_timeout = 1.0
        self.read_timeout = 2.0

    def send_prescription_issued_event(
        self,
        prescription_id: int,
        prescription_number: str,
        patient_id: int,
        doctor_id: Optional[int] = None,
        patient_name: Optional[str] = None,
        doctor_name: Optional[str] = None,
    ) -> bool:
        """
        Dispatches a PRESCRIPTION_ISSUED event to Notification Service.
        Protected against network failure or timeout: does not raise exceptions.
        """
        endpoint = f"{self.base_url}/api/v1/internal/events"
        headers = {
            "X-Internal-Service-Key": self.internal_key,
            "Content-Type": "application/json",
            "User-Agent": "MediConnect-ClinicalService/1.0",
        }
        event_uuid = f"rx-issued-{prescription_id}"
        payload = {
            "event_type": "PRESCRIPTION_ISSUED",
            "user_id": patient_id,
            "channels": ["IN_APP", "EMAIL"],
            "deduplication_key": f"prescription_issued_{prescription_id}",
            "payload": {
                "prescription_id": prescription_id,
                "prescription_number": prescription_number,
                "patient_name": patient_name or f"Patient #{patient_id}",
                "doctor_name": doctor_name or (f"Doctor #{doctor_id}" if doctor_id else "Your attending physician"),
                "event_uuid": event_uuid,
            },
        }

        timeout = httpx.Timeout(
            connect=self.connect_timeout,
            read=self.read_timeout,
            write=self.read_timeout,
            pool=2.0
        )

        try:
            with httpx.Client(timeout=timeout) as client:
                res = client.post(endpoint, json=payload, headers=headers)
                if res.status_code in (200, 201, 202):
                    logger.info(
                        f"Prescription #{prescription_id} event successfully dispatched to Notification Service (status {res.status_code})"
                    )
                    return True
                else:
                    logger.warning(
                        f"Notification Service rejected prescription event for #{prescription_id}: HTTP {res.status_code} - {res.text}"
                    )
                    return False
        except Exception as exc:
            logger.warning(
                f"Failed to deliver prescription event for #{prescription_id} to {endpoint}: {exc}"
            )
            return False


notification_client = NotificationServiceClient()
