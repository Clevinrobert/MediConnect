"""
Transactional Outbox Repository for Appointment Status Synchronization.
Encapsulates database operations for persisting, querying, and updating outbox records.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session
from app.models.outbox import AppointmentStatusSyncOutbox, OutboxStatus


class OutboxRepository:
    """Database repository for AppointmentStatusSyncOutbox model."""

    @staticmethod
    def create(
        db: Session,
        appointment_id: int,
        consultation_id: int,
        target_status: str,
        doctor_id: int,
    ) -> AppointmentStatusSyncOutbox:
        """Persists a new transactional outbox entry in PENDING status."""
        record = AppointmentStatusSyncOutbox(
            appointment_id=appointment_id,
            consultation_id=consultation_id,
            target_status=target_status,
            doctor_id=doctor_id,
            status=OutboxStatus.PENDING,
            attempt_count=0,
            max_attempts=5,
            next_retry_at=datetime.now(timezone.utc),
        )
        db.add(record)
        db.flush()
        return record

    @staticmethod
    def get_pending_records(db: Session, limit: int = 50) -> List[AppointmentStatusSyncOutbox]:
        """Fetches pending or retry-eligible outbox records for dispatch."""
        now_utc = datetime.now(timezone.utc)
        stmt = (
            select(AppointmentStatusSyncOutbox)
            .where(
                AppointmentStatusSyncOutbox.status.in_([OutboxStatus.PENDING, OutboxStatus.FAILED]),
                AppointmentStatusSyncOutbox.attempt_count < AppointmentStatusSyncOutbox.max_attempts,
                or_(
                    AppointmentStatusSyncOutbox.next_retry_at == None,  # noqa: E711
                    AppointmentStatusSyncOutbox.next_retry_at <= now_utc,
                ),
            )
            .order_by(AppointmentStatusSyncOutbox.id.asc())
            .limit(limit)
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def mark_delivered(db: Session, outbox_id: int) -> Optional[AppointmentStatusSyncOutbox]:
        """Marks an outbox entry as successfully DELIVERED."""
        record = db.get(AppointmentStatusSyncOutbox, outbox_id)
        if record:
            record.status = OutboxStatus.DELIVERED
            record.processed_at = datetime.now(timezone.utc)
            record.last_error = None
            db.flush()
        return record

    @staticmethod
    def mark_attempt_failed(
        db: Session, outbox_id: int, error_message: str, backoff_base_seconds: int = 15
    ) -> Optional[AppointmentStatusSyncOutbox]:
        """Records a failed dispatch attempt with exponential backoff."""
        record = db.get(AppointmentStatusSyncOutbox, outbox_id)
        if record:
            record.attempt_count += 1
            record.last_error = error_message[:2000] if error_message else "Unknown error"
            if record.attempt_count >= record.max_attempts:
                record.status = OutboxStatus.DEAD_LETTER
                record.next_retry_at = None
            else:
                record.status = OutboxStatus.FAILED
                backoff_seconds = backoff_base_seconds * (2 ** (record.attempt_count - 1))
                record.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=backoff_seconds)
            db.flush()
        return record

