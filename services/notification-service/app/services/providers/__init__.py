"""
Provider registry and factory.
"""

from typing import Dict
from app.services.providers.base import (
    NotificationProvider,
    DeliveryResult,
    CHANNEL_IN_APP,
    CHANNEL_EMAIL,
    CHANNEL_SMS,
    CHANNEL_WHATSAPP,
    SUPPORTED_CHANNELS,
)
from app.services.providers.email_provider import EmailProvider
from app.services.providers.sms_provider import SMSProvider
from app.services.providers.whatsapp_provider import WhatsAppProvider
from app.services.providers.in_app_provider import InAppProvider

_providers: Dict[str, NotificationProvider] = {}


def get_provider(channel: str) -> NotificationProvider:
    """Factory function returning the singleton provider instance for a channel."""
    if channel not in _providers:
        if channel == CHANNEL_IN_APP:
            _providers[channel] = InAppProvider()
        elif channel == CHANNEL_EMAIL:
            _providers[channel] = EmailProvider()
        elif channel == CHANNEL_SMS:
            _providers[channel] = SMSProvider()
        elif channel == CHANNEL_WHATSAPP:
            _providers[channel] = WhatsAppProvider()
        else:
            raise ValueError(f"Unsupported notification channel: {channel}")
    return _providers[channel]


__all__ = [
    "NotificationProvider",
    "DeliveryResult",
    "EmailProvider",
    "SMSProvider",
    "WhatsAppProvider",
    "InAppProvider",
    "get_provider",
    "CHANNEL_IN_APP",
    "CHANNEL_EMAIL",
    "CHANNEL_SMS",
    "CHANNEL_WHATSAPP",
    "SUPPORTED_CHANNELS",
]

