"""
Tests for Delivery Orchestration, Multi-Channel Dispatch, and Deduplication.
"""

from fastapi.testclient import TestClient


def test_internal_event_deduplication(client: TestClient, internal_headers):
    payload = {
        "event_type": "APPOINTMENT_BOOKED",
        "user_id": 1,
        "title": "Booked",
        "message": "Your booking is confirmed",
        "deduplication_key": "booking-dedup-uuid-12345",
        "channels": ["in_app"],
    }

    # First event ingestion -> accepted
    resp1 = client.post("/api/v1/internal/events", headers=internal_headers, json=payload)
    assert resp1.status_code == 202
    data1 = resp1.json()
    assert data1["deduplicated"] is False
    notif_id = data1["notification_id"]

    # Second event ingestion with identical deduplication key -> deduplicated
    resp2 = client.post("/api/v1/internal/events", headers=internal_headers, json=payload)
    assert resp2.status_code == 202
    data2 = resp2.json()
    assert data2["deduplicated"] is True
    assert data2["notification_id"] == notif_id


def test_multi_channel_delivery_attempts(client: TestClient, internal_headers, admin_headers):
    # Ingest event requesting multiple channels: in_app, email, sms
    payload = {
        "event_type": "APPOINTMENT_REMINDER",
        "user_id": 1,
        "title": "Reminder",
        "message": "Appointment tomorrow",
        "channels": ["in_app", "email", "sms"],
        "recipient_email": "jane@example.com",
        "recipient_phone": "+15550001",
    }
    resp = client.post("/api/v1/internal/events", headers=internal_headers, json=payload)
    assert resp.status_code == 202
    notif_id = resp.json()["notification_id"]
    assert "in_app" in resp.json()["dispatched_channels"]
    assert "email" in resp.json()["dispatched_channels"]
    assert "sms" in resp.json()["dispatched_channels"]

    # Verify delivery attempts via internal inspection endpoint
    del_resp = client.get(f"/api/v1/internal/delivery/{notif_id}", headers=internal_headers)
    assert del_resp.status_code == 200
    attempts = del_resp.json()["attempts"]
    assert len(attempts) >= 3
    channels = {a["channel"] for a in attempts}
    assert {"in_app", "email", "sms"}.issubset(channels)

