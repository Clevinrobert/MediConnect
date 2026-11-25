"""Transactional Outbox Dispatcher for Telehealth Service."""

import logging
from typing import Optional, Dict, Any, Callable
import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.outbox import OutboxEvent, OutboxStatus
from app.repositories.outbox_repository import OutboxRepository

logger = logging.getLogger(__name__)


class OutboxDispatcher:
    def __init__(
        self,
        db_factory: Callable[[], Session],
        target_url: Optional[str] = None,
        internal_key: Optional[str] = None,
        timeout: float = 5.0,
        batch_size: int = 50,
        abandoned_timeout_seconds: int = 300,
        base_backoff_seconds: float = 2.0,
        max_backoff_seconds: float = 300.0,
        http_client: Optional[httpx.AsyncClient] = None,
    ):
        self.db_factory = db_factory
        self.target_url = (target_url or settings.NOTIFICATION_SERVICE_URL).rstrip("/")
        self.internal_key = internal_key or settings.internal_key
        self.timeout = timeout
        self.batch_size = batch_size
        self.abandoned_timeout_seconds = abandoned_timeout_seconds
        self.base_backoff_seconds = base_backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self._custom_client = http_client

    async def dispatch_pending(self, limit: Optional[int] = None) -> Dict[str, int]:
        stats = {
            "recovered": 0,
            "claimed": 0,
            "delivered": 0,
            "retried": 0,
            "dead_letter": 0,
        }

        db = self.db_factory()
        try:
            repo = OutboxRepository(db)
            stats["recovered"] = repo.recover_abandoned_events(
                abandoned_timeout_seconds=self.abandoned_timeout_seconds
            )

            claim_limit = limit or self.batch_size
            events = repo.fetch_and_claim_eligible_events(limit=claim_limit)
            stats["claimed"] = len(events)

            if not events:
                return stats

            for event in events:
                success, error_msg = await self._deliver_event(event)
                if success:
                    repo.mark_delivered(event)
                    stats["delivered"] += 1
                else:
                    repo.mark_failed(
                        event=event,
                        error_message=error_msg or "Unknown delivery error",
                        base_backoff=self.base_backoff_seconds,
                        max_backoff=self.max_backoff_seconds,
                    )
                    if event.status == OutboxStatus.DEAD_LETTER:
                        stats["dead_letter"] += 1
                    else:
                        stats["retried"] += 1

            return stats
        finally:
            db.close()

    async def _deliver_event(self, event: OutboxEvent) -> tuple[bool, Optional[str]]:
        endpoint = f"{self.target_url}/api/v1/internal/events"
        headers = {
            "X-Internal-Service-Key": self.internal_key,
            "Content-Type": "application/json",
            "User-Agent": "MediConnect-TelehealthOutbox/1.0",
        }

        payload = event.payload or {}
        body = {
            "user_id": payload.get("user_id") or payload.get("recipient_id") or 0,
            "event_type": event.event_type,
            "title": payload.get("title") or f"Telehealth Notification: {event.event_type}",
            "message": payload.get("message") or f"Event {event.event_type} on session {event.aggregate_id}",
            "resource_type": event.aggregate_type,
            "resource_id": str(event.aggregate_id),
            "deduplication_key": event.event_uuid,
            "channels": payload.get("channels") or ["in_app"],
            "payload": {
                **payload,
                "event_uuid": event.event_uuid,
                "aggregate_type": event.aggregate_type,
                "aggregate_id": event.aggregate_id,
            },
        }

        try:
            if self._custom_client:
                resp = await self._custom_client.post(endpoint, json=body, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(endpoint, json=body, headers=headers)

            if resp.status_code in (200, 201, 202):
                logger.info(f"Outbox event {event.event_uuid} delivered successfully (HTTP {resp.status_code})")
                return True, None
            else:
                err = f"Target rejected event with HTTP {resp.status_code}: {resp.text[:300]}"
                logger.warning(f"Outbox event {event.event_uuid} failed: {err}")
                return False, err
        except Exception as exc:
            err = f"Transport error during delivery: {type(exc).__name__}: {str(exc)}"
            logger.warning(f"Outbox event {event.event_uuid} delivery exception: {err}")
            return False, err

