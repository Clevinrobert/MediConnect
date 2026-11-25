"""
SQLAlchemy 2.0 ORM Mappings for Telehealth Session Events.
Table: session_events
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


class SessionEventTypeEnum(str, Enum):
    SESSION_CREATED = "SESSION_CREATED"
    PARTICIPANT_JOINED = "PARTICIPANT_JOINED"
    PARTICIPANT_LEFT = "PARTICIPANT_LEFT"
    SESSION_STARTED = "SESSION_STARTED"
    SESSION_ENDED = "SESSION_ENDED"
    SESSION_CANCELLED = "SESSION_CANCELLED"
    PROVIDER_ERROR = "PROVIDER_ERROR"


class SessionEvent(Base):
    """
    Auditable lifecycle events for a telehealth session.
    Strictly forbids storing clinical discussions or video/audio streams.
    """
    __tablename__ = "session_events"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    session_id = Column(
        BigInteger,
        ForeignKey("telehealth_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type = Column(String(64), nullable=False, index=True)
    actor_id = Column(BigInteger, nullable=False)
    event_timestamp = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
    )
    event_metadata = Column(Text, nullable=True)  # JSON-encoded sanitized operational metadata
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
    )

    session = relationship("TelehealthSession", back_populates="events")

    __table_args__ = (
        Index("idx_session_event_lookup", "session_id", "event_type"),
    )

    def __repr__(self) -> str:
        return f"<SessionEvent id={self.id} session_id={self.session_id} event='{self.event_type}'>"

