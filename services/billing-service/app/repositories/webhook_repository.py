"""Repository for Billing Webhook Events."""

from typing import Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.webhook_event import BillingWebhookEvent


class WebhookRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_provider_and_event_id(self, provider: str, event_id: str) -> Optional[BillingWebhookEvent]:
        stmt = select(BillingWebhookEvent).where(
            BillingWebhookEvent.provider == provider,
            BillingWebhookEvent.event_id == event_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def create(self, event: BillingWebhookEvent) -> BillingWebhookEvent:
        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)
        return event

    def mark_processed(
        self,
        event: BillingWebhookEvent,
        status: str = "processed",
        error_message: Optional[str] = None,
    ) -> BillingWebhookEvent:
        event.processing_status = status
        event.error_message = error_message
        event.processed_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(event)
        return event

