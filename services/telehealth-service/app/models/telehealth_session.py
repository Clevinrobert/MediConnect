"""
SQLAlchemy 2.0 ORM Mappings for Telehealth Sessions.
Table: telehealth_sessions
"""

from enum import Enum
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.external import PK_BIGINT


class TelehealthStatusEnum(str, Enum):
    SCHEDULED = "SCHEDULED"
    READY = "READY"
    WAITING = "WAITING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class TelehealthSession(Base):
    """
    Video consultation encounter associated with an appointment.
    One active telehealth session per eligible appointment.
    """
    __tablename__ = "telehealth_sessions"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    session_uuid = Column(String(36), unique=True, nullable=False, index=True)
    appointment_id = Column(BigInteger, unique=True, nullable=False, index=True)
    patient_id = Column(BigInteger, nullable=False, index=True)
    doctor_id = Column(BigInteger, nullable=False, index=True)
    provider = Column(String(32), nullable=False, default="mock")
    provider_room_id = Column(String(128), nullable=True)
    meeting_url = Column(String(512), nullable=True)
    status = Column(
        String(32),
        nullable=False,
        default=TelehealthStatusEnum.SCHEDULED.value,
        index=True,
    )
    scheduled_start_at = Column(DateTime(timezone=True), nullable=False)
    scheduled_end_at = Column(DateTime(timezone=True), nullable=False)
    actual_start_at = Column(DateTime(timezone=True), nullable=True)
    actual_end_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
        index=True,
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=func.now(),
        onupdate=func.now(),
    )
    created_by_id = Column(BigInteger, nullable=False)

    # Relationships
    participants = relationship(
        "SessionParticipant",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    events = relationship(
        "SessionEvent",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("appointment_id", name="uq_telehealth_session_appointment"),
        Index("idx_telehealth_patient_status", "patient_id", "status"),
        Index("idx_telehealth_doctor_status", "doctor_id", "status"),
    )

    def __repr__(self) -> str:
        return f"<TelehealthSession id={self.id} uuid='{self.session_uuid}' appt_id={self.appointment_id} status='{self.status}'>"

