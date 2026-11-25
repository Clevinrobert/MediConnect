"""Repository for Consumed Events deduplication in Notification Service."""

from typing import Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.consumed_event import ConsumedEvent


class ConsumedEventRepository:
    @staticmethod
    def get_by_uuid(db: Session, event_uuid: str) -> Optional[ConsumedEvent]:
        stmt = select(ConsumedEvent).where(ConsumedEvent.event_uuid == event_uuid)
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def record_consumed(
        db: Session,
        event_uuid: str,
        event_type: str,
        source_service: str = "unknown",
        consumer: str = "notification_service",
        notification_id: Optional[int] = None,
    ) -> ConsumedEvent:
        event = ConsumedEvent(
            event_uuid=event_uuid,
            event_type=event_type,
            source_service=source_service,
            consumer=consumer,
            notification_id=notification_id,
            processed_at=datetime.utcnow(),
        )
        db.add(event)
        db.flush()
        return event
