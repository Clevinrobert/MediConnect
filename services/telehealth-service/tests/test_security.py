"""
Tests for Security and Token Verification in Telehealth Service.
"""

from fastapi.testclient import TestClient
from tests.conftest import create_test_token
from app.core.security import TokenVerifier


def test_valid_token_verification():
    token = create_test_token(user_id=1, role="patient", email="jane@example.com")
    payload = TokenVerifier.verify_access_token(token)
    assert payload["user_id"] == 1
    assert payload["role"] == "patient"


def test_expired_token_rejection(client: TestClient):
    expired = create_test_token(user_id=1, role="patient", email="jane@example.com", exp_offset=-3600)
    resp = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401


def test_tampered_token_rejection(client: TestClient):
    tampered = create_test_token(user_id=1, role="patient", email="jane@example.com", secret="wrong-secret")
    resp = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {tampered}"})
    assert resp.status_code == 401

