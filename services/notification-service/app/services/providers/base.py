"""
Abstract base class and types for Notification Delivery Providers.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Dict, Any

CHANNEL_IN_APP = "in_app"
CHANNEL_EMAIL = "email"
CHANNEL_SMS = "sms"
CHANNEL_WHATSAPP = "whatsapp"

SUPPORTED_CHANNELS = {CHANNEL_IN_APP, CHANNEL_EMAIL, CHANNEL_SMS, CHANNEL_WHATSAPP}


@dataclass
class DeliveryResult:
    """Standardized result returned by all delivery providers."""
    success: bool
    provider: str
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None
    response_payload: Optional[str] = None


class NotificationProvider(ABC):
    """Abstract interface for all notification delivery providers."""

    @abstractmethod
    async def send(
        self,
        recipient: str,
        title: str,
        message: str,
        **kwargs: Any,
    ) -> DeliveryResult:
        """
        Deliver a notification to the specified recipient.
        Must never raise uncaught exceptions; errors should be captured in DeliveryResult.
        """
        pass

