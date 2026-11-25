"""
WhatsApp Notification Provider (Meta Cloud API / Twilio and Mock modes).
Zero PII logging: masks phone numbers and never logs message content.
"""

import uuid
import logging
from typing import Any
import httpx
from app.core.config import settings
from app.core.logging import mask_destination
from app.services.providers.base import NotificationProvider, DeliveryResult

logger = logging.getLogger(__name__)


class WhatsAppProvider(NotificationProvider):
    """WhatsApp delivery provider with live Meta/Twilio and mock support."""

    def __init__(self) -> None:
        self.backend = settings.WHATSAPP_BACKEND.lower()
        self.provider_name = "meta-wa" if self.backend == "meta" else "mock-whatsapp"

    async def send(
        self,
        recipient: str,
        title: str,
        message: str,
        **kwargs: Any,
    ) -> DeliveryResult:
        if not recipient:
            return DeliveryResult(
                success=False,
                provider=self.provider_name,
                error_message="Recipient phone number is required",
            )

        masked_to = mask_destination(recipient)

        # Mock / Test mode
        if self.backend != "meta" or settings.IS_TESTING:
            msg_id = f"mock-wa-{uuid.uuid4().hex[:12]}"
            logger.info(f"[MOCK WHATSAPP] To: {masked_to} | Message ID: {msg_id}")
            return DeliveryResult(
                success=True,
                provider=self.provider_name,
                provider_message_id=msg_id,
                response_payload=f'{{"status": "delivered", "mock": true, "recipient": "{masked_to}"}}',
            )

        # Live Meta Cloud API
        try:
            url = f"https://graph.facebook.com/v19.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
            headers = {
                "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            }
            body = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient,
                "type": "text",
                "text": {"preview_url": False, "body": f"*{title}*\n\n{message}" if title else message},
            }

            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=body, headers=headers)
                if resp.status_code in (200, 201):
                    res_data = resp.json()
                    messages = res_data.get("messages", [{}])
                    wa_id = messages[0].get("id", f"wa-{uuid.uuid4().hex[:10]}") if messages else "wa-sent"
                    logger.info(f"[META WHATSAPP] Outbound message dispatched to {masked_to} | ID: {wa_id}")
                    return DeliveryResult(
                        success=True,
                        provider="meta-wa",
                        provider_message_id=wa_id,
                        response_payload=f'{{"status": "sent", "id": "{wa_id}"}}',
                    )
                else:
                    logger.error(f"[META WHATSAPP] Delivery failed to {masked_to} with HTTP {resp.status_code}")
                    return DeliveryResult(
                        success=False,
                        provider="meta-wa",
                        error_message=f"HTTP {resp.status_code}",
                        response_payload=resp.text,
                    )
        except Exception as exc:
            logger.error(f"Failed to send WhatsApp message to {masked_to}: {type(exc).__name__}")
            return DeliveryResult(
                success=False,
                provider="meta-wa",
                error_message=str(exc),
            )
