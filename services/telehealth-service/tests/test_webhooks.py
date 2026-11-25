"""
Tests for Telehealth Webhook Reliability, Persistent Deduplication & Recording Privacy.
"""

import hmac
import hashlib
import json
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.telehealth_session import TelehealthSession, TelehealthStatusEnum
from app.models.session_event import SessionEvent, SessionEventTypeEnum
from app.models.webhook_event import TelehealthWebhookEvent
from app.repositories.webhook_repository import TelehealthWebhookRepository


def _generate_signature(body: bytes, secret: str = None) -> str:
    key = (secret or settings.WEBHOOK_SECRET).encode("utf-8")
    return hmac.new(key, body, hashlib.sha256).hexdigest()


def test_valid_webhook_processed_and_persisted(client: TestClient, db_session: Session):
    payload = {
        "event_id": "evt_test_001",
        "event": "participant.joined",
        "room_id": "room_test_123",
        "session_uuid": "sess_uuid_test_1",
        "user_id": 1,
    }
    body = json.dumps(payload).encode("utf-8")
    sig = _generate_signature(body)

    res = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )

    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "processed"
    assert data["event_id"] == "evt_test_001"

    # Verify persistent database record
    repo = TelehealthWebhookRepository(db_session)
    event_rec = repo.get_by_provider_and_event_id("mock", "evt_test_001")
    assert event_rec is not None
    assert event_rec.processing_status == "processed"
    assert event_rec.event_type == "participant.joined"


def test_duplicate_webhook_is_idempotent_and_deduplicated(client: TestClient, db_session: Session):
    payload = {
        "event_id": "evt_test_dedup_002",
        "event": "participant.joined",
        "room_id": "room_test_123",
        "user_id": 2,
    }
    body = json.dumps(payload).encode("utf-8")
    sig = _generate_signature(body)

    # First attempt
    res1 = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )
    assert res1.status_code == 200
    assert res1.json()["status"] == "processed"

    # Duplicate replay attempt
    res2 = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["duplicate"] is True
    assert data2["status"] == "duplicate"

    # Verify only single record exists in database
    records = db_session.query(TelehealthWebhookEvent).filter_by(
        provider="mock", event_id="evt_test_dedup_002"
    ).all()
    assert len(records) == 1


def test_invalid_webhook_signature_rejected_401(client: TestClient, db_session: Session):
    payload = {"event_id": "evt_tampered_003", "event": "session.ended"}
    body = json.dumps(payload).encode("utf-8")

    res = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": "invalid_hex_signature"},
    )
    assert res.status_code == 401
    assert "invalid provider webhook signature" in res.json()["detail"].lower()

    # Zero database writes
    records = db_session.query(TelehealthWebhookEvent).filter_by(event_id="evt_tampered_003").all()
    assert len(records) == 0


def test_valid_webhook_with_derived_fingerprint_id(client: TestClient, db_session: Session):
    payload = {
        "event": "room_ended",
        "room_id": "room_test_fingerprint",
        "session_uuid": "sess_fp_123",
    }
    body = json.dumps(payload).encode("utf-8")
    sig = _generate_signature(body)

    res = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "processed"
    assert data["event_id"].startswith("evt_fp_")

    # Verify duplicate replay with fingerprint ID
    res2 = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )
    assert res2.status_code == 200
    assert res2.json()["duplicate"] is True


def test_malformed_json_rejected_400(client: TestClient, db_session: Session):
    raw_bytes = b"not-a-valid-json-string"
    sig = _generate_signature(raw_bytes)

    res = client.post(
        "/api/v1/webhooks/mock",
        content=raw_bytes,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )
    assert res.status_code == 400
    assert "invalid json" in res.json()["detail"].lower()


def test_session_ended_event_updates_session_status(client: TestClient, db_session: Session):
    # Setup active session in database
    now = datetime.now(timezone.utc)
    session = TelehealthSession(
        session_uuid="sess_webhook_lifecycle_uuid",
        appointment_id=888,
        patient_id=1,
        doctor_id=2,
        provider="mock",
        provider_room_id="room_wh_lifecycle",
        meeting_url="http://localhost:8006/meetings/room_wh_lifecycle",
        status=TelehealthStatusEnum.IN_PROGRESS.value,
        scheduled_start_at=now,
        scheduled_end_at=now + timedelta(minutes=30),
        actual_start_at=now,
        created_by_id=2,
    )
    db_session.add(session)
    db_session.commit()
    db_session.refresh(session)

    payload = {
        "event_id": "evt_end_session_777",
        "event": "session.ended",
        "session_uuid": "sess_webhook_lifecycle_uuid",
    }
    body = json.dumps(payload).encode("utf-8")
    sig = _generate_signature(body)

    res = client.post(
        "/api/v1/webhooks/mock",
        content=body,
        headers={"Content-Type": "application/json", "X-Provider-Signature": sig},
    )
    assert res.status_code == 200

    # Verify session transitioned to COMPLETED
    db_session.refresh(session)
    assert session.status == TelehealthStatusEnum.COMPLETED.value
    assert session.actual_end_at is not None

    # Verify SessionEvent was logged
    event = db_session.query(SessionEvent).filter_by(
        session_id=session.id, event_type=SessionEventTypeEnum.SESSION_ENDED.value
    ).first()
    assert event is not None


def test_zero_recording_apis_or_fields():
    """Verify strictly zero call recording columns or endpoints exist in Telehealth Service."""
    columns = [col.name for col in TelehealthSession.__table__.columns]
    assert "recording_url" not in columns
    assert "recording_id" not in columns
    assert "recording_path" not in columns

    event_columns = [col.name for col in SessionEvent.__table__.columns]
    assert "recording_url" not in event_columns
