"""SQLAlchemy model for Consumed Events deduplication in Notification Service."""

from datetime import datetime
from sqlalchemy import Column, Integer, BigInteger, String, DateTime, Index
from app.db.session import Base
from app.models.external import PK_BIGINT


class ConsumedEvent(Base):
    __tablename__ = "consumed_events"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    event_uuid = Column(String(64), unique=True, nullable=False, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    source_service = Column(String(50), nullable=False)
    consumer = Column(String(50), nullable=False, default="notification_service")
    notification_id = Column(BigInteger, nullable=True)
    processed_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_consumed_events_uuid_type", "event_uuid", "event_type"),
    )
