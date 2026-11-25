"""Tests for configuration and environment parsing."""

from app.core.config import Settings


def test_billing_config_defaults():
    s = Settings()
    assert s.SERVICE_NAME == "billing-service"
    assert s.PORT == 8007
    assert "invoices" not in s.DATABASE_URL
    assert len(s.CORS_ORIGINS) >= 1

