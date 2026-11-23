"""
Tests for RBAC and HMAC Token Verification in Patient & Provider Service
Verifies token signature integrity, expiration enforcement, and role-based permissions.
"""

import time
import base64
import json
import hmac
import hashlib
import pytest
from fastapi.testclient import TestClient
from src.config import settings


def test_unauthenticated_request_to_protected_endpoint(client: TestClient):
    """Unauthenticated requests to protected endpoints return 401 Unauthorized."""
    # /patients/me requires authentication
    response = client.get("/api/v1/patients/me")
    assert response.status_code == 401
    assert "not authenticated" in response.json()["detail"].lower()


def test_malformed_token_header(client: TestClient):
    """Invalid Authorization header formats return 401 Unauthorized."""
    headers = {"Authorization": "Basic dXNlcjpwYXNz"}
    response = client.get("/api/v1/patients/me", headers=headers)
    assert response.status_code == 401

    headers2 = {"Authorization": "Bearer not-a-valid-token"}
    response2 = client.get("/api/v1/patients/me", headers=headers2)
    assert response2.status_code == 401


def test_tampered_token_signature_rejected(client: TestClient):
    """A token whose payload or signature was modified is rejected with 401."""
    # Generate valid payload signed with wrong key
    payload = {
        "sub": "1",
        "username": "hacker_admin",
        "roles": ["ADMIN"],
        "exp": int(time.time()) + 3600
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    fake_sig = hmac.new(b"wrong-secret-key", b64_payload.encode("ascii"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(fake_sig).decode("ascii").rstrip("=")
    token = f"{b64_payload}.{b64_sig}"

    response = client.get("/api/v1/admins/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert "invalid token" in response.json()["detail"].lower()


def test_expired_token_rejected(client: TestClient):
    """Expired token is rejected with 401."""
    key = settings.SECRET_KEY.encode("utf-8")
    payload = {
        "sub": "1",
        "username": "admin_expired",
        "roles": ["ADMIN"],
        "exp": int(time.time()) - 100  # already expired
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(key, b64_payload.encode("ascii"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    token = f"{b64_payload}.{b64_sig}"

    response = client.get("/api/v1/admins/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


def test_insufficient_role_returns_403(client: TestClient, patient_headers):
    """Valid token with insufficient role returns 403 Forbidden."""
    # Patient role attempting to access admin route
    response = client.get("/api/v1/admins/me", headers=patient_headers)
    assert response.status_code == 403
    assert "access denied" in response.json()["detail"].lower()
