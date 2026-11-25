"""
Tests for Security, JWT Authentication, and Internal Service Verification.
"""

from fastapi.testclient import TestClient
from tests.conftest import create_test_token
from app.core.security import TokenVerifier


def test_valid_token_verification():
    token = create_test_token(user_id=1, role="patient", email="jane@example.com")
    payload = TokenVerifier.verify_access_token(token)
    assert payload["user_id"] == 1
    assert payload["role"] == "patient"
    assert payload["email"] == "jane@example.com"


def test_expired_token_rejection(client: TestClient):
    # Expired 1 hour ago
    expired_token = create_test_token(user_id=1, role="patient", email="jane@example.com", exp_offset=-3600)
    response = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == 401
    assert "expired" in response.text.lower()


def test_invalid_signature_rejection(client: TestClient):
    tampered_token = create_test_token(user_id=1, role="patient", email="jane@example.com", secret="wrong-secret-key")
    response = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {tampered_token}"})
    assert response.status_code == 401
    assert "invalid" in response.text.lower()


def test_internal_service_key_valid(client: TestClient, internal_headers):
    response = client.post(
        "/api/v1/internal/events",
        headers=internal_headers,
        json={
            "event_type": "TEST_EVENT",
            "user_id": 1,
            "title": "Test Title",
            "message": "Test Body",
        },
    )
    assert response.status_code == 202
    assert response.json()["status"] == "accepted"


def test_internal_service_key_invalid(client: TestClient):
    response = client.post(
        "/api/v1/internal/events",
        headers={"X-Internal-Service-Key": "wrong-key"},
        json={
            "event_type": "TEST_EVENT",
            "user_id": 1,
            "title": "Test Title",
            "message": "Test Body",
        },
    )
    assert response.status_code == 401
    assert "invalid internal service key" in response.text.lower()

