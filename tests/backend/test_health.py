"""
Backend Health Endpoint Tests
Validates FastAPI application startup, OpenAPI schema generation, and health probes.
"""

import pytest
from httpx import AsyncClient, ASGITransport
from backend.fastapi_app.main import app


@pytest.mark.asyncio
async def test_fastapi_health_endpoint():
    """Verify GET /api/v1/health returns HTTP 200 and healthy status."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["version"] == "1.0.0"
        assert "timestamp" in data


@pytest.mark.asyncio
async def test_fastapi_readiness_endpoint():
    """Verify GET /api/v1/health/ready returns valid status and database metadata."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health/ready")
        assert response.status_code in (200, 503)
        data = response.json()
        assert data["status"] in ("ready", "not_ready")
        assert "database" in data
        assert "connected" in data["database"]
        assert "engine" in data["database"]


@pytest.mark.asyncio
async def test_openapi_schema_generated():
    """Verify OpenAPI schema is available and registers all v1 endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert schema["info"]["title"] == "MediConnect REST API"
        paths = schema.get("paths", {})
        assert "/api/v1/health" in paths
        assert "/api/v1/health/ready" in paths
        assert "/api/v1/auth/me" in paths

