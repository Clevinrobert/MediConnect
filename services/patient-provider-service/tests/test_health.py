"""
Tests for Health & Readiness Probes in Patient & Provider Service
"""

import pytest
from fastapi.testclient import TestClient


def test_health_check_liveness(client: TestClient):
    """Verifies that the /health liveness probe returns 200 OK and healthy status."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "patient-provider-service"
    assert "version" in data
    assert "timestamp" in data


def test_readiness_probe_success(client: TestClient):
    """Verifies that /health/ready returns 200 OK when database is accessible."""
    response = client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["service"] == "patient-provider-service"
    assert data["database"]["connected"] is True
    assert "engine" in data["database"]
    assert "database" in data["database"]


def test_v1_health_routes(client: TestClient):
    """Verifies that health probe is accessible under /api/v1 prefix as well."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
