"""Tests for Billing Service authentication and security."""

from fastapi.testclient import TestClient
from tests.conftest import make_token


def test_valid_token_allows_access(client: TestClient, patient_headers):
    response = client.get("/api/v1/invoices/", headers=patient_headers)
    assert response.status_code == 200


def test_missing_token_rejected(client: TestClient):
    response = client.get("/api/v1/invoices/")
    assert response.status_code == 401


def test_expired_token_rejected(client: TestClient):
    expired_token = make_token(user_id=25, role="patient", expired=True)
    response = client.get("/api/v1/invoices/", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()

