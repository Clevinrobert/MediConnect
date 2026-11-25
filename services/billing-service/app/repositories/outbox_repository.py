"""Repository for Transactional Outbox Events in Billing Service."""

from typing import List, Optional
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import select, or_, and_
from app.models.outbox import OutboxEvent, OutboxStatus


class OutboxRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, event: OutboxEvent) -> OutboxEvent:
        self.db.add(event)
        self.db.flush()
        return event

    def get_by_id(self, event_id: int) -> Optional[OutboxEvent]:
        stmt = select(OutboxEvent).where(OutboxEvent.id == event_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_uuid(self, event_uuid: str) -> Optional[OutboxEvent]:
        stmt = select(OutboxEvent).where(OutboxEvent.event_uuid == event_uuid)
        return self.db.execute(stmt).scalar_one_or_none()

    def fetch_eligible_events(self, limit: int = 50) -> List[OutboxEvent]:
        """
        Fetch pending events eligible for dispatch:
        status == 'pending' and (next_retry_at IS NULL or next_retry_at <= now).
        """
        now = datetime.utcnow()
        stmt = (
            select(OutboxEvent)
            .where(
                OutboxEvent.status == OutboxStatus.PENDING,
                or_(OutboxEvent.next_retry_at.is_(None), OutboxEvent.next_retry_at <= now),
            )
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def fetch_and_claim_eligible_events(self, limit: int = 50) -> List[OutboxEvent]:
        """
        Claim eligible events safely. Sets status to 'processing' and increments attempt_count.
        """
        now = datetime.utcnow()
        # Attempt row-level locking where supported; fallback cleanly on SQLite
        try:
            stmt = (
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == OutboxStatus.PENDING,
                    or_(OutboxEvent.next_retry_at.is_(None), OutboxEvent.next_retry_at <= now),
                )
                .order_by(OutboxEvent.created_at.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            events = list(self.db.execute(stmt).scalars().all())
        except Exception:
            # Fallback for SQLite which doesn't support skip_locked
            stmt = (
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == OutboxStatus.PENDING,
                    or_(OutboxEvent.next_retry_at.is_(None), OutboxEvent.next_retry_at <= now),
                )
                .order_by(OutboxEvent.created_at.asc())
                .limit(limit)
            )
            events = list(self.db.execute(stmt).scalars().all())

        for event in events:
            event.status = OutboxStatus.PROCESSING
            event.claimed_at = now
            event.attempt_count += 1
            self.db.add(event)

        self.db.commit()
        for event in events:
            self.db.refresh(event)
        return events

    def recover_abandoned_events(self, abandoned_timeout_seconds: int = 300) -> int:
        """
        Recover events stuck in 'processing' state past timeout.
        Resets them to 'pending' so they can be re-dispatched.
        """
        cutoff = datetime.utcnow() - timedelta(seconds=abandoned_timeout_seconds)
        stmt = (
            select(OutboxEvent)
            .where(
                OutboxEvent.status == OutboxStatus.PROCESSING,
                or_(OutboxEvent.claimed_at.is_(None), OutboxEvent.claimed_at <= cutoff),
            )
        )
        abandoned = list(self.db.execute(stmt).scalars().all())
        for event in abandoned:
            event.status = OutboxStatus.PENDING
            event.claimed_at = None
            self.db.add(event)
        if abandoned:
            self.db.commit()
        return len(abandoned)

    def mark_delivered(self, event: OutboxEvent) -> OutboxEvent:
        event.status = OutboxStatus.DELIVERED
        event.processed_at = datetime.utcnow()
        event.last_error = None
        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)
        return event

    def mark_failed(
        self,
        event: OutboxEvent,
        error_message: str,
        base_backoff: float = 2.0,
        max_backoff: float = 300.0,
    ) -> OutboxEvent:
        event.last_error = error_message[:2000]
        if event.attempt_count >= event.max_attempts:
            event.status = OutboxStatus.DEAD_LETTER
            event.next_retry_at = None
        else:
            event.status = OutboxStatus.PENDING
            # Exponential backoff: base * 2^(attempt - 1)
            backoff_sec = min(max_backoff, base_backoff * (2 ** max(0, event.attempt_count - 1)))
            import random
            jitter = random.uniform(0, 0.2 * backoff_sec)
            event.next_retry_at = datetime.utcnow() + timedelta(seconds=backoff_sec + jitter)

        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)
        return event

