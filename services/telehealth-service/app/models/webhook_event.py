"""SQLAlchemy model for Telehealth Webhook Events deduplication."""

from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, UniqueConstraint
from app.db.session import Base
from app.models.external import PK_BIGINT


class TelehealthWebhookEvent(Base):
    __tablename__ = "telehealth_webhook_events"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    event_id = Column(String(128), nullable=False, index=True)
    provider = Column(String(50), nullable=False, default="mock", index=True)
    event_type = Column(String(64), nullable=False, index=True)
    session_uuid = Column(String(36), nullable=True, index=True)
    payload_json = Column(Text, nullable=True)
    processing_status = Column(
        String(32),
        nullable=False,
        default="received",
        index=True,
    )  # received, processed, duplicate, ignored, failed
    error_message = Column(String(512), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_telehealth_webhook_event"),
    )

    def __repr__(self) -> str:
        return f"<TelehealthWebhookEvent id={self.id} provider='{self.provider}' event_id='{self.event_id}' status='{self.processing_status}'>"

