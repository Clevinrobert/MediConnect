"""
SQLAlchemy 2.0 ORM Mappings for Notification Templates.
Safe anti-injection template storage for standardized notification messages.
"""

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    Boolean,
    DateTime,
    Index,
    func,
)
from app.db.session import Base
from app.models.external import PK_BIGINT


class NotificationTemplate(Base):
    """
    Standardized notification template.
    Table: notification_templates
    """
    __tablename__ = "notification_templates"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    channel = Column(String(32), nullable=False, default="in_app")  # in_app, email, sms, whatsapp
    subject_template = Column(String(255), nullable=True)
    body_template = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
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
        Index("idx_template_event_channel", "event_type", "channel"),
    )

    def __repr__(self) -> str:
        return f"<NotificationTemplate id={self.id} name='{self.name}' event='{self.event_type}' channel='{self.channel}'>"

