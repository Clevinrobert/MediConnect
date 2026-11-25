"""
SQLAlchemy 2.0 ORM Mappings for User Notification Preferences.
Allows users to configure per-channel and per-event-type delivery opt-ins/opt-outs.
"""

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
)
from app.db.session import Base
from app.models.external import PK_BIGINT


class NotificationPreference(Base):
    """
    User notification preferences per channel and event type.
    Table: notification_preferences
    """
    __tablename__ = "notification_preferences"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(
        BigInteger,
        nullable=False,
        index=True,
    )
    channel = Column(String(32), nullable=False, index=True)  # in_app, email, sms, whatsapp
    event_type = Column(String(64), nullable=False, default="*")  # '*' means all events
    is_enabled = Column(Boolean, nullable=False, default=True)
    email_destination = Column(String(255), nullable=True)
    phone_destination = Column(String(32), nullable=True)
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

    __table_args__ = (
        UniqueConstraint("user_id", "channel", "event_type", name="uq_user_channel_event"),
    )

    def __repr__(self) -> str:
        return f"<NotificationPreference id={self.id} user_id={self.user_id} channel='{self.channel}' event='{self.event_type}' enabled={self.is_enabled}>"

