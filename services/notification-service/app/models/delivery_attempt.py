"""
SQLAlchemy 2.0 ORM Mappings for Notification Delivery Attempts.
Tracks delivery status, retry attempts, provider responses, and dead-letter queue.
"""

from enum import Enum
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.external import PK_BIGINT


class DeliveryStatusEnum(str, Enum):
    """Delivery attempt status."""
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class NotificationDeliveryAttempt(Base):
    """
    Per-channel delivery attempt and retry tracker.
    Table: notification_delivery_attempts
    """
    __tablename__ = "notification_delivery_attempts"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    notification_id = Column(
        BigInteger,
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel = Column(String(32), nullable=False)  # in_app, email, sms, whatsapp
    recipient = Column(String(255), nullable=False)
    status = Column(
        String(32),
        nullable=False,
        default=DeliveryStatusEnum.PENDING.value,
        index=True,
    )
    provider = Column(String(64), nullable=True)  # mock, smtp, twilio, meta
    provider_message_id = Column(String(255), nullable=True)
    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    next_retry_at = Column(DateTime(timezone=True), nullable=True, index=True)
    error_message = Column(Text, nullable=True)
    response_payload = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    notification = relationship("Notification", back_populates="delivery_attempts")

    __table_args__ = (
        Index("idx_delivery_status_next_retry", "status", "next_retry_at"),
    )

    def __repr__(self) -> str:
        return f"<NotificationDeliveryAttempt id={self.id} notif_id={self.notification_id} channel='{self.channel}' status='{self.status}' retry={self.retry_count}>"

