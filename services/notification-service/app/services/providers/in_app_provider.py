"""
In-App Notification Provider.
Confirms creation and storage of in-app notification records.
"""

import uuid
import logging
from typing import Any
from app.services.providers.base import NotificationProvider, DeliveryResult

logger = logging.getLogger(__name__)


class InAppProvider(NotificationProvider):
    """In-app delivery provider. In-app notifications are stored directly in DB."""

    async def send(
        self,
        recipient: str,
        title: str,
        message: str,
        **kwargs: Any,
    ) -> DeliveryResult:
        msg_id = f"in-app-{uuid.uuid4().hex[:12]}"
        logger.debug(f"[IN-APP NOTIFICATION] Stored for User ID: {recipient} | Msg ID: {msg_id}")
        return DeliveryResult(
            success=True,
            provider="in_app",
            provider_message_id=msg_id,
            response_payload=f'{{"status": "delivered", "channel": "in_app", "recipient": "{recipient}"}}',
        )
