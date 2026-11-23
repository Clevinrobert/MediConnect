"""
Health and Diagnostics Tests
Verifies Kubernetes liveness (/health), readiness (/ready), and root metadata.
"""

def test_root_metadata(client):
    """Verifies service metadata at root endpoint."""
    res = client.get("/")
    assert res.status_code == 200
    data = res.json()
    assert data["service"] == "appointment-service"
    assert data["status"] == "operational"
    assert data["api_v1"] == "/api/v1"


def test_health_liveness_probe(client):
    """Verifies Kubernetes liveness probe returns 200 OK."""
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "appointment-service"
    assert "version" in data


def test_ready_readiness_probe(client):
    """Verifies Kubernetes readiness probe returns 200 OK with active database."""
    res = client.get("/ready")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ready"
    assert data["database"]["connected"] is True

