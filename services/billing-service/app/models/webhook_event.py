"""SQLAlchemy model for Billing Webhook Events deduplication."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, UniqueConstraint
from app.db.session import Base


class BillingWebhookEvent(Base):
    __tablename__ = "billing_webhook_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(128), nullable=False, index=True)
    provider = Column(String(50), nullable=False, default="mock", index=True)
    event_type = Column(String(64), nullable=False, index=True)
    payload_json = Column(Text, nullable=True)
    processing_status = Column(String(32), nullable=False, default="received", index=True)  # received, processed, duplicate, ignored, failed
    error_message = Column(String(512), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_billing_webhook_event"),
    )

