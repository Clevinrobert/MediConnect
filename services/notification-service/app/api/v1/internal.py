"""
Internal M2M Microservice Ingestion Endpoints.
Secured with constant-time HMAC comparison of X-Internal-Service-Key.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import require_internal_service
from app.core.exceptions import NotFoundException
from app.repositories.notification_repository import NotificationRepository
from app.repositories.consumed_event_repository import ConsumedEventRepository
from app.services.notification_service import NotificationService
from app.schemas.event import EventIngestRequest, EventIngestResponse
from app.schemas.notification import NotificationResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal", tags=["Internal Events"])


@router.post("/events", response_model=EventIngestResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_event(
    payload: EventIngestRequest,
    _internal: bool = Depends(require_internal_service),
    db: Session = Depends(get_db),
):
    """
    Ingest domain event from peer microservices (Appointment, Clinical, Identity, Monolith).
    Renders message via templates (or uses custom override) and delivers to target channels.
    """
    logger.info(
        f"[INTERNAL EVENT] Ingesting '{payload.event_type}' for user {payload.user_id} (dedup: {payload.deduplication_key})"
    )

    # Persistent consumer deduplication check
    event_uuid = payload.deduplication_key or (payload.payload or {}).get("event_uuid")
    if event_uuid:
        existing_consumed = ConsumedEventRepository.get_by_uuid(db, event_uuid)
        if existing_consumed:
            logger.info(f"[CONSUMER DEDUP] Event '{event_uuid}' already consumed. Acknowledging idempotently.")
            return EventIngestResponse(
                status="accepted",
                notification_id=existing_consumed.notification_id or 0,
                deduplicated=True,
                dispatched_channels=[],
                message="Event already consumed and deduplicated",
            )

    notification, was_deduplicated, dispatched = await NotificationService.create_notification(
        db=db,
        user_id=payload.user_id,
        event_type=payload.event_type,
        title=payload.title,
        message=payload.message,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        deduplication_key=payload.deduplication_key,
        channels=payload.channels,
        recipient_email=payload.recipient_email,
        recipient_phone=payload.recipient_phone,
        payload=payload.payload,
    )

    if event_uuid:
        try:
            ConsumedEventRepository.record_consumed(
                db=db,
                event_uuid=event_uuid,
                event_type=payload.event_type,
                source_service=payload.resource_type or "unknown",
                notification_id=notification.id if notification else None,
            )
            db.commit()
        except Exception:
            db.rollback()

    return EventIngestResponse(
        status="accepted",
        notification_id=notification.id,
        deduplicated=was_deduplicated,
        dispatched_channels=dispatched,
        message="Event deduplicated" if was_deduplicated else "Event accepted and dispatched",
    )


@router.post("/notifications", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
async def create_internal_notification(
    payload: EventIngestRequest,
    _internal: bool = Depends(require_internal_service),
    db: Session = Depends(get_db),
):
    """Create in-app notification directly via internal service authentication."""
    notification, _, _ = await NotificationService.create_notification(
        db=db,
        user_id=payload.user_id,
        event_type=payload.event_type,
        title=payload.title,
        message=payload.message,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        deduplication_key=payload.deduplication_key,
        channels=["in_app"],
        payload=payload.payload,
    )
    return notification


@router.get("/delivery/{notification_id}")
def get_internal_delivery_status(
    notification_id: int,
    _internal: bool = Depends(require_internal_service),
    db: Session = Depends(get_db),
):
    """Inspect delivery attempts for a notification via internal API."""
    notification = NotificationRepository.get_by_id(db, notification_id)
    if not notification:
        raise NotFoundException(f"Notification {notification_id} not found")

    return {
        "notification_id": notification.id,
        "event_type": notification.event_type,
        "is_read": notification.is_read,
        "created_at": notification.created_at,
        "attempts": [
            {
                "id": a.id,
                "channel": a.channel,
                "recipient": a.recipient,
                "status": a.status,
                "retry_count": a.retry_count,
                "provider_message_id": a.provider_message_id,
            }
            for a in notification.delivery_attempts
        ],
    }

