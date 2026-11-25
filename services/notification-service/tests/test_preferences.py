"""
Tests for User Notification Preferences API.
"""

from fastapi.testclient import TestClient


def test_get_and_update_preferences(client: TestClient, patient_headers):
    # Initially user preferences list
    resp = client.get("/api/v1/preferences", headers=patient_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["user_id"] == 1

    # Update email preference
    put_resp = client.put(
        "/api/v1/preferences",
        headers=patient_headers,
        json={
            "channel": "email",
            "event_type": "*",
            "is_enabled": False,
            "email_destination": "jane.custom@example.com",
        },
    )
    assert put_resp.status_code == 200
    pref = put_resp.json()
    assert pref["channel"] == "email"
    assert pref["is_enabled"] is False
    assert pref["email_destination"] == "jane.custom@example.com"

    # Verify preference reflected
    resp2 = client.get("/api/v1/preferences", headers=patient_headers)
    prefs = resp2.json()["preferences"]
    email_pref = next(p for p in prefs if p["channel"] == "email")
    assert email_pref["is_enabled"] is False


def test_preference_user_isolation(client: TestClient, patient_headers, doctor_headers, admin_headers):
    # Patient tries to get doctor preferences
    resp = client.get("/api/v1/preferences/2", headers=patient_headers)
    assert resp.status_code == 403

    # Admin can view doctor preferences
    admin_resp = client.get("/api/v1/preferences/2", headers=admin_headers)
    assert admin_resp.status_code == 200
    assert admin_resp.json()["user_id"] == 2

