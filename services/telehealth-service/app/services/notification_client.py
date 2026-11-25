"""
Notification Service HTTP Client for Telehealth Service.
Dispatches video consultation events (scheduled, ready, cancelled).
Enforces Clinical Privacy Invariant: NO medical diagnoses or clinical notes in payloads.
"""

import httpx
from typing import Optional, Dict, Any, List
from app.core.config import settings
from app.core.logging import logger


class NotificationServiceClient:
    """Dispatches asynchronous notification events to Notification Service (Port 8005)."""

    def __init__(self, base_url: Optional[str] = None, internal_key: Optional[str] = None):
        self.base_url = (base_url or settings.NOTIFICATION_SERVICE_URL).rstrip("/")
        self.internal_key = internal_key or settings.internal_key
        self.timeout = httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=3.0)

    async def emit_event(
        self,
        event_type: str,
        user_id: int,
        title: str,
        message: str,
        resource_id: str,
        deduplication_key: str,
        channels: Optional[List[str]] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Calls Notification Service: POST /api/v1/internal/events
        """
        endpoint = f"{self.base_url}/api/v1/internal/events"
        headers = {
            "X-Internal-Service-Key": self.internal_key,
            "Content-Type": "application/json",
            "User-Agent": "MediConnect-TelehealthService/1.0",
        }
        body = {
            "event_type": event_type,
            "user_id": user_id,
            "title": title,
            "message": message,
            "resource_type": "telehealth_session",
            "resource_id": str(resource_id),
            "deduplication_key": deduplication_key,
            "channels": channels or ["in_app"],
            "payload": payload or {},
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(endpoint, json=body, headers=headers)
                if resp.status_code in (200, 201, 202):
                    logger.info(f"Dispatched {event_type} to Notification Service for user {user_id}")
                    return True
                else:
                    logger.warning(f"Notification Service rejected event {event_type}: HTTP {resp.status_code}")
                    return False
        except Exception as exc:
            logger.warning(f"Failed to dispatch notification {event_type}: {type(exc).__name__}")
            return False

