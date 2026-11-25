"""
Tests for Delivery Providers (Email, SMS, WhatsApp, In-App) and PII/PHI Masking.
"""

import pytest
import logging
from app.core.logging import mask_destination
from app.services.providers import (
    get_provider,
    EmailProvider,
    SMSProvider,
    WhatsAppProvider,
    InAppProvider,
    CHANNEL_EMAIL,
    CHANNEL_SMS,
    CHANNEL_WHATSAPP,
    CHANNEL_IN_APP,
)


def test_destination_masking():
    assert mask_destination("jane.doe@example.com") == "j***e@example.com"
    assert mask_destination("a@b.com") == "a***@b.com"
    assert mask_destination("+15551234567") == "+1***567"
    assert mask_destination("123") == "1***"
    assert mask_destination("") == "[EMPTY]"
    assert mask_destination(None) == "[EMPTY]"


@pytest.mark.asyncio
async def test_email_mock_provider(caplog):
    provider = get_provider(CHANNEL_EMAIL)
    assert isinstance(provider, EmailProvider)

    with caplog.at_level(logging.INFO):
        result = await provider.send(
            recipient="patient@example.com",
            title="Appointment Confirmed",
            message="Private clinical sensitive content that should NEVER be logged",
        )
    assert result.success is True
    assert result.provider_message_id is not None
    assert "mock-email" in result.provider_message_id

    # Verify logging privacy: message body must NEVER appear in logs
    log_text = caplog.text
    assert "Private clinical sensitive content" not in log_text
    assert "patient@example.com" not in log_text  # Must be masked
    assert "p***t@example.com" in log_text


@pytest.mark.asyncio
async def test_sms_mock_provider(caplog):
    provider = get_provider(CHANNEL_SMS)
    assert isinstance(provider, SMSProvider)

    with caplog.at_level(logging.INFO):
        result = await provider.send(
            recipient="+15551234567",
            title="Alert",
            message="Your verification OTP is 123456",
        )
    assert result.success is True
    assert "mock-sms" in result.provider_message_id

    # Verify SMS body and full number are NOT logged
    log_text = caplog.text
    assert "Your verification OTP" not in log_text
    assert "+15551234567" not in log_text
    assert "+1***567" in log_text


@pytest.mark.asyncio
async def test_whatsapp_mock_provider(caplog):
    provider = get_provider(CHANNEL_WHATSAPP)
    assert isinstance(provider, WhatsAppProvider)

    with caplog.at_level(logging.INFO):
        result = await provider.send(
            recipient="+15559876543",
            title="MediConnect",
            message="Sensitive patient notification message body",
        )
    assert result.success is True
    assert "mock-wa" in result.provider_message_id

    # Verify WhatsApp body and number are NOT logged
    log_text = caplog.text
    assert "Sensitive patient notification" not in log_text
    assert "+15559876543" not in log_text
    assert "+1***543" in log_text


@pytest.mark.asyncio
async def test_in_app_provider():
    provider = get_provider(CHANNEL_IN_APP)
    assert isinstance(provider, InAppProvider)

    result = await provider.send(
        recipient="1",
        title="New Update",
        message="System update notification",
    )
    assert result.success is True
    assert result.provider == "in_app"


@pytest.mark.asyncio
async def test_missing_recipient():
    provider = get_provider(CHANNEL_EMAIL)
    result = await provider.send(recipient="", title="Subject", message="Body")
    assert result.success is False
    assert "required" in result.error_message.lower()
