"""
SQLAlchemy 2.0 ORM Mappings for Notifications.
Matches Django core.models.Notification with exact schema parity.
Migration Origin: 0006_add_notification_model.py
"""

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.external import PK_BIGINT


class Notification(Base):
    """
    In-app and channel-dispatched notification record.
    Matches Django core.models.Notification table 'notifications'.
    """
    __tablename__ = "notifications"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(
        BigInteger,
        nullable=False,
        index=True,
    )
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    event_type = Column(String(64), nullable=False, index=True)
    resource_type = Column(String(64), nullable=True, default="")
    resource_id = Column(String(64), nullable=True, default="")
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
        index=True,
    )
    read_at = Column(DateTime(timezone=True), nullable=True)
    deduplication_key = Column(String(255), nullable=True)

    # Relationships
    delivery_attempts = relationship(
        "NotificationDeliveryAttempt",
        back_populates="notification",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "deduplication_key",
            name="unique_user_deduplication_key",
        ),
        Index("idx_notification_user_is_read", "user_id", "is_read"),
        Index("idx_notification_user_created", "user_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Notification id={self.id} user_id={self.user_id} event_type='{self.event_type}' is_read={self.is_read}>"

