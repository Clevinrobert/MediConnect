"""
Repository for Notification Delivery Attempts.
Hardened with atomic job claiming and zombie crash recovery.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import select, update, or_
from app.models.delivery_attempt import NotificationDeliveryAttempt, DeliveryStatusEnum


class DeliveryRepository:
    """Repository operations for delivery attempts and worker queue."""

    @staticmethod
    def create_attempt(
        db: Session, attempt: NotificationDeliveryAttempt
    ) -> NotificationDeliveryAttempt:
        db.add(attempt)
        db.flush()
        db.refresh(attempt)
        return attempt

    @staticmethod
    def get_attempt(db: Session, attempt_id: int) -> Optional[NotificationDeliveryAttempt]:
        return db.get(NotificationDeliveryAttempt, attempt_id)

    @staticmethod
    def get_attempts_by_notification(
        db: Session, notification_id: int
    ) -> List[NotificationDeliveryAttempt]:
        stmt = (
            select(NotificationDeliveryAttempt)
            .where(NotificationDeliveryAttempt.notification_id == notification_id)
            .order_by(NotificationDeliveryAttempt.created_at.asc())
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_pending_attempts(
        db: Session, limit: int = 50
    ) -> List[NotificationDeliveryAttempt]:
        """Fetch pending attempts whose next_retry_at is <= now or null (engine-agnostic)."""
        stmt = (
            select(NotificationDeliveryAttempt)
            .where(
                NotificationDeliveryAttempt.status == DeliveryStatusEnum.PENDING.value,
            )
            .order_by(NotificationDeliveryAttempt.created_at.asc())
        )
        all_pending = list(db.execute(stmt).scalars().all())
        now = datetime.now(timezone.utc)
        results = []

        for attempt in all_pending:
            if attempt.next_retry_at is None:
                results.append(attempt)
            else:
                retry_at = attempt.next_retry_at
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                if retry_at <= now:
                    results.append(attempt)
            if len(results) >= limit:
                break

        return results

    @staticmethod
    def claim_attempt_atomically(db: Session, attempt_id: int) -> bool:
        """
        Atomically transition status from PENDING to SENDING.
        Returns True if this worker successfully claimed the attempt, False if already claimed.
        Prevents concurrent workers from picking up the same attempt.
        """
        stmt = (
            update(NotificationDeliveryAttempt)
            .where(
                NotificationDeliveryAttempt.id == attempt_id,
                NotificationDeliveryAttempt.status == DeliveryStatusEnum.PENDING.value,
            )
            .values(status=DeliveryStatusEnum.SENDING.value)
        )
        result = db.execute(stmt)
        db.flush()
        return result.rowcount > 0

    @staticmethod
    def recover_zombie_sending_attempts(db: Session, max_age_seconds: int = 300) -> int:
        """
        Crash recovery: Reset attempts stuck in SENDING for longer than max_age_seconds back to PENDING.
        """
        threshold = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
        stmt = (
            update(NotificationDeliveryAttempt)
            .where(
                NotificationDeliveryAttempt.status == DeliveryStatusEnum.SENDING.value,
                NotificationDeliveryAttempt.updated_at <= threshold,
            )
            .values(status=DeliveryStatusEnum.PENDING.value)
        )
        result = db.execute(stmt)
        db.flush()
        return result.rowcount

    @staticmethod
    def get_failed_attempts(
        db: Session, limit: int = 50
    ) -> List[NotificationDeliveryAttempt]:
        stmt = (
            select(NotificationDeliveryAttempt)
            .where(
                or_(
                    NotificationDeliveryAttempt.status == DeliveryStatusEnum.FAILED.value,
                    NotificationDeliveryAttempt.status == DeliveryStatusEnum.DEAD_LETTER.value,
                )
            )
            .order_by(NotificationDeliveryAttempt.updated_at.desc())
            .limit(limit)
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def update_status(
        db: Session,
        attempt_id: int,
        status: str,
        provider_message_id: Optional[str] = None,
        error_message: Optional[str] = None,
        response_payload: Optional[str] = None,
        next_retry_at: Optional[datetime] = None,
        increment_retry: bool = False,
    ) -> Optional[NotificationDeliveryAttempt]:
        attempt = db.get(NotificationDeliveryAttempt, attempt_id)
        if not attempt:
            return None

        attempt.status = status
        if provider_message_id:
            attempt.provider_message_id = provider_message_id
        if error_message is not None:
            attempt.error_message = error_message
        if response_payload is not None:
            attempt.response_payload = response_payload
        if next_retry_at is not None:
            attempt.next_retry_at = next_retry_at
        if increment_retry:
            attempt.retry_count += 1

        db.flush()
        db.refresh(attempt)
        return attempt
