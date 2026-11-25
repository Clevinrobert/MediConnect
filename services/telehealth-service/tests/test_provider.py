"""
Tests for Meeting Provider Abstraction and Webhooks.
"""

import hmac
import hashlib
import json
import pytest
from fastapi.testclient import TestClient
from app.providers import get_meeting_provider
from app.core.config import settings


@pytest.mark.asyncio
async def test_mock_provider_creation_and_tokens():
    provider = get_meeting_provider()
    meeting = await provider.create_meeting(
        session_uuid="uuid-12345",
        title="Test Consultation",
        scheduled_start=None,
        scheduled_end=None,
    )
    assert meeting.room_id is not None
    assert "meet.mediconnect.local" in meeting.meeting_url

    access = await provider.generate_participant_access(
        room_id=meeting.room_id,
        user_id=1,
        role="PATIENT",
        ttl_minutes=60,
    )
    assert access.participant_token.startswith("tok_1_")
    assert access.expires_at is not None


def test_provider_webhook_valid_and_invalid_signature(client: TestClient):
    body = {"event": "room_ended", "room_id": "room_12345"}
    body_bytes = json.dumps(body).encode("utf-8")

    # Correct signature
    valid_sig = hmac.new(settings.WEBHOOK_SECRET.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    resp = client.post(
        "/api/v1/webhooks/mock",
        data=body_bytes,
        headers={"Content-Type": "application/json", "X-Provider-Signature": valid_sig},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "processed"

    # Invalid signature -> 401
    resp_bad = client.post(
        "/api/v1/webhooks/mock",
        data=body_bytes,
        headers={"Content-Type": "application/json", "X-Provider-Signature": "wrong-signature"},
    )
    assert resp_bad.status_code == 401

