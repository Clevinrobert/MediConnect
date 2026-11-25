"""
Unit and Integration Tests for /health and /ready probes.
"""

from unittest.mock import patch
from fastapi.testclient import TestClient


def test_health_endpoint_success(client: TestClient):
    """Verify /health returns 200 OK and expected JSON schema."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "clinical-service"
    assert data["status"] == "healthy"


def test_api_v1_health_endpoint_success(client: TestClient):
    """Verify /api/v1/health alias returns identical healthy status."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "clinical-service"
    assert data["status"] == "healthy"


def test_ready_endpoint_success(client: TestClient):
    """Verify /ready returns 200 OK when database is responsive."""
    response = client.get("/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "clinical-service"
    assert data["status"] == "ready"
    assert "database" in data
    assert data["database"]["connected"] is True
    assert data["database"]["error"] is None
    # Verify no credentials leaked
    assert "password" not in str(data).lower()
    assert "secret" not in str(data).lower()


def test_ready_endpoint_db_failure(client: TestClient):
    """Verify /ready returns 503 Service Unavailable when database probe fails."""
    with patch("app.api.health.check_db_connection") as mock_check:
        mock_check.return_value = (
            False,
            "Database connectivity check failed: Connection refused",
            {"engine": "MySQL", "host": "127.0.0.1", "port": 3306, "database": "mediconnect"},
        )
        response = client.get("/ready")
        assert response.status_code == 503
        data = response.json()
        assert data["service"] == "clinical-service"
        assert data["status"] == "unhealthy"
        assert data["database"]["connected"] is False
        assert "Connection refused" in data["database"]["error"]


def test_root_endpoint_metadata(client: TestClient):
    """Verify GET / returns service information and port 8004."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "clinical-service"
    assert data["version"] == "1.0.0"
    assert data["status"] == "operational"
    assert data["port"] == 8004

