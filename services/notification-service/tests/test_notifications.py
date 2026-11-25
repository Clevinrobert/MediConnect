"""
Tests for In-App Notifications API and Workflows.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.notification import Notification


def test_list_notifications_empty(client: TestClient, patient_headers):
    response = client.get("/api/v1/notifications", headers=patient_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["total"] == 0
    assert data["unread_count"] == 0


def test_create_and_read_notification(client: TestClient, patient_headers, internal_headers, db_session: Session):
    # Ingest notification via internal endpoint
    ingest_resp = client.post(
        "/api/v1/internal/events",
        headers=internal_headers,
        json={
            "event_type": "APPOINTMENT_BOOKED",
            "user_id": 1,
            "title": "Appointment Confirmed",
            "message": "Your appointment is confirmed for tomorrow.",
            "resource_type": "appointment",
            "resource_id": "101",
            "channels": ["in_app"],
        },
    )
    assert ingest_resp.status_code == 202
    notif_id = ingest_resp.json()["notification_id"]

    # Check unread count
    unread_resp = client.get("/api/v1/notifications/unread-count", headers=patient_headers)
    assert unread_resp.status_code == 200
    assert unread_resp.json()["unread_count"] >= 1

    # Get notification by ID
    get_resp = client.get(f"/api/v1/notifications/{notif_id}", headers=patient_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["title"] == "Appointment Confirmed"
    assert get_resp.json()["is_read"] is False

    # Mark as read
    mark_resp = client.patch(f"/api/v1/notifications/{notif_id}/read", headers=patient_headers)
    assert mark_resp.status_code == 200
    assert mark_resp.json()["is_read"] is True

    # Check unread count decremented
    unread_resp2 = client.get("/api/v1/notifications/unread-count", headers=patient_headers)
    assert unread_resp2.json()["unread_count"] == 0


def test_recipient_isolation(client: TestClient, patient_headers, doctor_headers, internal_headers):
    # Create notification for User 1 (patient)
    ingest = client.post(
        "/api/v1/internal/events",
        headers=internal_headers,
        json={
            "event_type": "PRESCRIPTION_ISSUED",
            "user_id": 1,
            "title": "Prescription Available",
            "message": "Prescription #RX-101 is available.",
            "channels": ["in_app"],
        },
    )
    notif_id = ingest.json()["notification_id"]

    # Doctor (User 2) cannot access Patient's (User 1) notification
    get_resp = client.get(f"/api/v1/notifications/{notif_id}", headers=doctor_headers)
    assert get_resp.status_code == 403

    # Patient (User 1) can access it
    get_resp_ok = client.get(f"/api/v1/notifications/{notif_id}", headers=patient_headers)
    assert get_resp_ok.status_code == 200


def test_bulk_mark_read(client: TestClient, patient_headers, internal_headers):
    # Create two unread notifications
    for i in range(2):
        client.post(
            "/api/v1/internal/events",
            headers=internal_headers,
            json={
                "event_type": f"EVENT_{i}",
                "user_id": 1,
                "title": f"Notif {i}",
                "message": f"Message {i}",
                "channels": ["in_app"],
            },
        )

    bulk_resp = client.patch("/api/v1/notifications/read-all", headers=patient_headers)
    assert bulk_resp.status_code == 200
    assert bulk_resp.json()["marked_count"] >= 2

    unread = client.get("/api/v1/notifications/unread-count", headers=patient_headers)
    assert unread.json()["unread_count"] == 0


def test_delete_notification(client: TestClient, patient_headers, internal_headers):
    ingest = client.post(
        "/api/v1/internal/events",
        headers=internal_headers,
        json={
            "event_type": "TO_DELETE",
            "user_id": 1,
            "title": "Delete Me",
            "message": "Body",
            "channels": ["in_app"],
        },
    )
    notif_id = ingest.json()["notification_id"]

    del_resp = client.delete(f"/api/v1/notifications/{notif_id}", headers=patient_headers)
    assert del_resp.status_code == 204

    get_resp = client.get(f"/api/v1/notifications/{notif_id}", headers=patient_headers)
    assert get_resp.status_code == 404

