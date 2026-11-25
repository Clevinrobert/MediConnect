"""
Tests for Notification Service Configuration.
"""

from app.core.config import Settings, settings


def test_service_defaults():
    assert settings.SERVICE_NAME == "notification-service"
    assert settings.SERVICE_PORT == 8005
    assert settings.EMAIL_BACKEND in ("mock", "smtp")
    assert settings.SMS_BACKEND in ("mock", "twilio")
    assert settings.WHATSAPP_BACKEND in ("mock", "meta")


def test_database_url_masking():
    masked = settings.masked_db_url
    assert "password" not in masked.lower() or "***" in masked


def test_cors_origins():
    assert isinstance(settings.CORS_ORIGINS, list)
    assert len(settings.CORS_ORIGINS) > 0

