"""
Health & Readiness Probe Tests
Verifies Kubernetes liveness and readiness probe behaviors.
"""


def test_liveness_probe(client):
    """GET /health must return 200 OK with healthy status."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "identity-service"
    assert "version" in data
    assert "timestamp" in data


def test_readiness_probe_with_sqlite_fallback(client):
    """GET /health/ready must return 200 OK when database is accessible."""
    response = client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["database"]["connected"] is True
    assert data["database"]["engine"] == "SQLite"

