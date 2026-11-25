"""
Tests for Telehealth Service Configuration.
"""

from app.core.config import settings


def test_service_defaults():
    assert settings.SERVICE_NAME == "telehealth-service"
    assert settings.SERVICE_PORT == 8006
    assert settings.MEETING_PROVIDER == "mock"


def test_database_url_masking():
    masked = settings.masked_db_url
    assert "password" not in masked.lower() or "***" in masked


def test_cors_origins():
    assert isinstance(settings.cors_origins_list, list)
    assert len(settings.cors_origins_list) > 0

