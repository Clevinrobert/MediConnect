"""
Tests for Delivery Worker, Exponential Backoff Retries, Atomic Claiming, and Dead-Letter Queue.
"""

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from app.models.notification import Notification
from app.models.delivery_attempt import NotificationDeliveryAttempt, DeliveryStatusEnum
from app.repositories.delivery_repository import DeliveryRepository
from app.workers.notification_worker import run_worker_batch


@pytest.mark.asyncio
async def test_worker_retries_and_dead_letter(db_session: Session):
    # 1. Create a notification
    notif = Notification(
        user_id=1,
        title="Retry Test",
        message="This is a test for retries",
        event_type="TEST_RETRY",
    )
    db_session.add(notif)
    db_session.flush()

    # 2. Create a pending attempt with 0 retries (simulating past failure scheduled for now)
    past_time = datetime.now(timezone.utc) - timedelta(seconds=10)
    attempt = NotificationDeliveryAttempt(
        notification_id=notif.id,
        channel="email",
        recipient="test@example.com",
        status=DeliveryStatusEnum.PENDING.value,
        retry_count=0,
        max_retries=3,
        next_retry_at=past_time,
    )
    db_session.add(attempt)
    db_session.commit()

    # 3. Run worker batch - mock email succeeds on retry
    processed = await run_worker_batch(db_session, batch_size=10)
    assert processed >= 1

    db_session.refresh(attempt)
    assert attempt.status == DeliveryStatusEnum.SENT.value


@pytest.mark.asyncio
async def test_dead_letter_on_retry_exhaustion(db_session: Session):
    # Create notification
    notif = Notification(
        user_id=1,
        title="Exhaustion Test",
        message="Test dead letter",
        event_type="TEST_DLQ",
    )
    db_session.add(notif)
    db_session.flush()

    # Create an attempt that has already reached max_retries (retry_count=3, max_retries=3)
    attempt = NotificationDeliveryAttempt(
        notification_id=notif.id,
        channel="email",
        recipient="invalid@recipient",
        status=DeliveryStatusEnum.PENDING.value,
        retry_count=3,
        max_retries=3,
        next_retry_at=datetime.now(timezone.utc) - timedelta(seconds=10),
    )
    db_session.add(attempt)
    db_session.commit()

    # Run worker batch
    processed = await run_worker_batch(db_session, batch_size=10)
    assert processed >= 1

    db_session.refresh(attempt)
    assert attempt.status == DeliveryStatusEnum.DEAD_LETTER.value
    assert "exhausted" in attempt.error_message.lower()


def test_atomic_worker_claiming(db_session: Session):
    notif = Notification(user_id=1, title="Claim Test", message="Body", event_type="TEST_CLAIM")
    db_session.add(notif)
    db_session.flush()

    attempt = NotificationDeliveryAttempt(
        notification_id=notif.id,
        channel="email",
        recipient="claim@example.com",
        status=DeliveryStatusEnum.PENDING.value,
    )
    db_session.add(attempt)
    db_session.commit()

    # First worker claims -> True
    claimed1 = DeliveryRepository.claim_attempt_atomically(db_session, attempt.id)
    assert claimed1 is True

    # Second concurrent worker tries to claim -> False
    claimed2 = DeliveryRepository.claim_attempt_atomically(db_session, attempt.id)
    assert claimed2 is False


def test_zombie_sending_crash_recovery(db_session: Session):
    notif = Notification(user_id=1, title="Zombie Test", message="Body", event_type="TEST_ZOMBIE")
    db_session.add(notif)
    db_session.flush()

    # Simulate attempt stuck in SENDING from 10 minutes ago due to crash
    old_time = datetime.now(timezone.utc) - timedelta(minutes=10)
    attempt = NotificationDeliveryAttempt(
        notification_id=notif.id,
        channel="sms",
        recipient="+15550001",
        status=DeliveryStatusEnum.SENDING.value,
        updated_at=old_time,
    )
    db_session.add(attempt)
    db_session.commit()

    # Run crash recovery
    recovered = DeliveryRepository.recover_zombie_sending_attempts(db_session, max_age_seconds=300)
    assert recovered >= 1

    db_session.refresh(attempt)
    assert attempt.status == DeliveryStatusEnum.PENDING.value


def test_admin_force_retry_endpoint(client: TestClient, admin_headers, db_session: Session):
    # Create notification with dead-letter attempt
    notif = Notification(
        user_id=1,
        title="Admin Retry Test",
        message="Body",
        event_type="TEST_ADMIN_RETRY",
    )
    db_session.add(notif)
    db_session.flush()

    attempt = NotificationDeliveryAttempt(
        notification_id=notif.id,
        channel="email",
        recipient="user@example.com",
        status=DeliveryStatusEnum.DEAD_LETTER.value,
        retry_count=3,
        max_retries=3,
    )
    db_session.add(attempt)
    db_session.commit()

    # Admin calls retry endpoint
    retry_resp = client.post(
        f"/api/v1/admin/notifications/{notif.id}/retry",
        headers=admin_headers,
    )
    assert retry_resp.status_code == 200
    retried_list = retry_resp.json()
    assert len(retried_list) >= 1
    assert retried_list[0]["status"] == DeliveryStatusEnum.SENT.value
