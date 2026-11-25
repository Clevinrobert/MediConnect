"""
SQLAlchemy 2.0 ORM Model for Transactional Appointment Status Sync Outbox.
Guarantees durable, idempotent, and fault-tolerant status synchronization
from Clinical Service (Port 8004) to Appointment Service (Port 8003).
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, BigInteger, Integer, String, Text, DateTime, Index
from app.db.session import Base
from app.models.external import PK_BIGINT


class OutboxStatus:
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    DEAD_LETTER = "DEAD_LETTER"


class AppointmentStatusSyncOutbox(Base):
    """
    Transactional outbox table for recording appointment status transitions.
    Committed in the same database transaction as clinical consultation completion/start.
    """
    __tablename__ = "appointment_status_sync_outbox"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    outbox_uuid = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()), index=True)
    appointment_id = Column(BigInteger, nullable=False, index=True)
    consultation_id = Column(BigInteger, nullable=False, index=True)
    target_status = Column(String(32), nullable=False)  # 'IN_PROGRESS', 'COMPLETED'
    doctor_id = Column(BigInteger, nullable=False)
    status = Column(String(20), nullable=False, default=OutboxStatus.PENDING, index=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    next_retry_at = Column(DateTime, nullable=True, index=True)
    claimed_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    processed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_outbox_status_retry", "status", "next_retry_at"),
        Index("idx_outbox_appt_consult", "appointment_id", "consultation_id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "outbox_uuid": self.outbox_uuid,
            "appointment_id": self.appointment_id,
            "consultation_id": self.consultation_id,
            "target_status": self.target_status,
            "doctor_id": self.doctor_id,
            "status": self.status,
            "attempt_count": self.attempt_count,
            "max_attempts": self.max_attempts,
            "next_retry_at": self.next_retry_at.isoformat() if self.next_retry_at else None,
            "last_error": self.last_error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "processed_at": self.processed_at.isoformat() if self.processed_at else None,
        }

