"""Repository for Telehealth Webhook Events."""

from typing import Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.webhook_event import TelehealthWebhookEvent


class TelehealthWebhookRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_provider_and_event_id(self, provider: str, event_id: str) -> Optional[TelehealthWebhookEvent]:
        stmt = select(TelehealthWebhookEvent).where(
            TelehealthWebhookEvent.provider == provider,
            TelehealthWebhookEvent.event_id == event_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def create(self, event: TelehealthWebhookEvent, commit: bool = True) -> TelehealthWebhookEvent:
        self.db.add(event)
        if commit:
            self.db.commit()
            self.db.refresh(event)
        else:
            self.db.flush()
        return event

    def mark_processed(
        self,
        event: TelehealthWebhookEvent,
        status: str = "processed",
        error_message: Optional[str] = None,
        commit: bool = True,
    ) -> TelehealthWebhookEvent:
        event.processing_status = status
        event.error_message = error_message
        event.processed_at = datetime.utcnow()
        if commit:
            self.db.commit()
            self.db.refresh(event)
        else:
            self.db.flush()
        return event

