"""
SMS Notification Provider (Twilio and Mock modes).
Zero PII logging: masks phone numbers and never logs SMS text content.
"""

import uuid
import logging
from typing import Any
import httpx
from app.core.config import settings
from app.core.logging import mask_destination
from app.services.providers.base import NotificationProvider, DeliveryResult

logger = logging.getLogger(__name__)


class SMSProvider(NotificationProvider):
    """SMS delivery provider with live Twilio and mock support."""

    def __init__(self) -> None:
        self.backend = settings.SMS_BACKEND.lower()
        self.provider_name = "twilio" if self.backend == "twilio" else "mock-sms"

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
        if self.backend != "twilio" or settings.IS_TESTING:
            msg_id = f"mock-sms-{uuid.uuid4().hex[:12]}"
            logger.info(f"[MOCK SMS] To: {masked_to} | Message ID: {msg_id}")
            return DeliveryResult(
                success=True,
                provider=self.provider_name,
                provider_message_id=msg_id,
                response_payload=f'{{"status": "delivered", "mock": true, "recipient": "{masked_to}"}}',
            )

        # Live Twilio SMS
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
            auth = (settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
            data = {
                "From": settings.TWILIO_FROM_NUMBER,
                "To": recipient,
                "Body": f"{title}: {message}" if title else message,
            }

            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, data=data, auth=auth)
                if resp.status_code in (200, 201):
                    res_data = resp.json()
                    sid = res_data.get("sid", f"tw-{uuid.uuid4().hex[:10]}")
                    logger.info(f"[TWILIO SMS] Outbound SMS dispatched to {masked_to} | SID: {sid}")
                    return DeliveryResult(
                        success=True,
                        provider="twilio",
                        provider_message_id=sid,
                        response_payload=f'{{"status": "sent", "sid": "{sid}"}}',
                    )
                else:
                    logger.error(f"[TWILIO SMS] Delivery failed to {masked_to} with HTTP {resp.status_code}")
                    return DeliveryResult(
                        success=False,
                        provider="twilio",
                        error_message=f"HTTP {resp.status_code}",
                        response_payload=resp.text,
                    )
        except Exception as exc:
            logger.error(f"Failed to send SMS to {masked_to}: {type(exc).__name__}")
            return DeliveryResult(
                success=False,
                provider="twilio",
                error_message=str(exc),
            )
