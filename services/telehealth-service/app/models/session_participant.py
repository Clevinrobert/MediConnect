"""
SQLAlchemy 2.0 ORM Mappings for Telehealth Session Participants.
Table: session_participants
"""

from enum import Enum
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.external import PK_BIGINT


class ParticipantRoleEnum(str, Enum):
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"


class ConnectionStatusEnum(str, Enum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    RECONNECTING = "RECONNECTING"


class SessionParticipant(Base):
    """Tracks authorized participants entering or leaving a telehealth session."""
    __tablename__ = "session_participants"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    session_id = Column(
        BigInteger,
        ForeignKey("telehealth_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(BigInteger, nullable=False, index=True)
    participant_role = Column(String(32), nullable=False)
    joined_at = Column(DateTime(timezone=True), nullable=True)
    left_at = Column(DateTime(timezone=True), nullable=True)
    connection_status = Column(
        String(32),
        nullable=False,
        default=ConnectionStatusEnum.DISCONNECTED.value,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
    )

    session = relationship("TelehealthSession", back_populates="participants")

    __table_args__ = (
        Index("idx_participant_session_user", "session_id", "user_id"),
    )

    def __repr__(self) -> str:
        return f"<SessionParticipant id={self.id} session_id={self.session_id} user_id={self.user_id} role='{self.participant_role}'>"

