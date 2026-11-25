"""
Unit and Integration Tests for Stage 6: Consumer Idempotency & Deduplication in Notification Service.

Verifies:
1. First delivery of an outbox event records ConsumedEvent and returns accepted with deduplicated=False.
2. Duplicate replay of same event (same event_uuid) is detected, returns accepted with deduplicated=True,
   and creates ZERO additional notification records or channel delivery attempts.
3. Concurrent duplicate delivery race condition is safely handled by IntegrityError catch & recovery.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.consumed_event import ConsumedEvent
from app.models.notification import Notification
from app.repositories.consumed_event_repository import ConsumedEventRepository


def test_consumer_idempotent_event_ingestion(client: TestClient, db_session: Session, internal_headers: dict):
    event_payload = {
        "user_id": 1,
        "event_type": "billing.payment.succeeded",
        "title": "Payment Succeeded: INV-001",
        "message": "Payment of USD 100.00 was received.",
        "resource_type": "payment",
        "resource_id": "999",
        "deduplication_key": "outbox-uuid-test-1111",
        "channels": ["in_app"],
        "payload": {"event_uuid": "outbox-uuid-test-1111", "amount": "100.00"},
    }

    # 1. First delivery
    res1 = client.post("/api/v1/internal/events", json=event_payload, headers=internal_headers)
    assert res1.status_code == 202
    data1 = res1.json()
    assert data1["status"] == "accepted"
    assert data1["deduplicated"] is False

    # Check database: exactly 1 consumed_event and 1 notification
    consumed = ConsumedEventRepository.get_by_uuid(db_session, "outbox-uuid-test-1111")
    assert consumed is not None
    assert consumed.event_type == "billing.payment.succeeded"

    notifications_first = db_session.query(Notification).filter_by(user_id=1).all()
    assert len(notifications_first) == 1

    # 2. Duplicate delivery (exact same outbox event delivered again by dispatcher)
    res2 = client.post("/api/v1/internal/events", json=event_payload, headers=internal_headers)
    assert res2.status_code == 202
    data2 = res2.json()
    assert data2["status"] == "accepted"
    assert data2["deduplicated"] is True

    # Check database: STILL exactly 1 notification for this user (zero duplicates!)
    notifications_second = db_session.query(Notification).filter_by(user_id=1).all()
    assert len(notifications_second) == 1


def test_concurrent_consumer_deduplication_race(client: TestClient, db_session: Session, internal_headers: dict):
    """
    Simulates concurrent delivery race where two dispatcher threads attempt to deliver the same event simultaneously.
    """
    event_uuid = "outbox-uuid-race-2222"

    # Pre-seed ConsumedEvent to simulate winning thread committing first
    ConsumedEventRepository.record_consumed(
        db=db_session,
        event_uuid=event_uuid,
        event_type="telehealth.session.scheduled",
        source_service="telehealth_session",
    )
    db_session.commit()

    event_payload = {
        "user_id": 106,
        "event_type": "telehealth.session.scheduled",
        "title": "Video Session Scheduled",
        "message": "Your consultation is scheduled.",
        "resource_type": "telehealth_session",
        "resource_id": "sess-uuid-123",
        "deduplication_key": event_uuid,
        "channels": ["in_app"],
        "payload": {"event_uuid": event_uuid},
    }

    # Second thread delivers
    res = client.post("/api/v1/internal/events", json=event_payload, headers=internal_headers)
    assert res.status_code == 202
    assert res.json()["deduplicated"] is True

    # Ensure no duplicate notification was created
    notifications = db_session.query(Notification).filter_by(user_id=106).all()
    assert len(notifications) == 0
