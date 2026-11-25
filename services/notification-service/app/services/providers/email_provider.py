"""
Email Notification Provider (SMTP and Mock modes).
Zero PII logging: masks recipient addresses and never logs message bodies.
"""

import smtplib
import uuid
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any
from app.core.config import settings
from app.core.logging import mask_destination
from app.services.providers.base import NotificationProvider, DeliveryResult

logger = logging.getLogger(__name__)


class EmailProvider(NotificationProvider):
    """Email delivery provider with live SMTP and mock support."""

    def __init__(self) -> None:
        self.backend = settings.EMAIL_BACKEND.lower()
        self.provider_name = "smtp" if self.backend == "smtp" else "mock-email"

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
                error_message="Recipient email address is required",
            )

        masked_to = mask_destination(recipient)

        # Mock / Test mode
        if self.backend != "smtp" or settings.IS_TESTING:
            msg_id = f"mock-email-{uuid.uuid4().hex[:12]}"
            logger.info(
                f"[MOCK EMAIL] To: {masked_to} | Message ID: {msg_id}"
            )
            return DeliveryResult(
                success=True,
                provider=self.provider_name,
                provider_message_id=msg_id,
                response_payload=f'{{"status": "delivered", "mock": true, "recipient": "{masked_to}"}}',
            )

        # Live SMTP delivery
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = title
            msg["From"] = settings.DEFAULT_FROM_EMAIL
            msg["To"] = recipient

            part_text = MIMEText(message, "plain", "utf-8")
            msg.attach(part_text)

            if settings.SMTP_USE_SSL:
                server = smtplib.SMTP_SSL(
                    settings.SMTP_HOST,
                    settings.SMTP_PORT,
                    timeout=settings.SMTP_TIMEOUT_SECONDS,
                )
            else:
                server = smtplib.SMTP(
                    settings.SMTP_HOST,
                    settings.SMTP_PORT,
                    timeout=settings.SMTP_TIMEOUT_SECONDS,
                )
                if settings.SMTP_USE_TLS:
                    server.starttls()

            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)

            server.sendmail(settings.DEFAULT_FROM_EMAIL, [recipient], msg.as_string())
            server.quit()

            msg_id = f"smtp-{uuid.uuid4().hex[:12]}"
            logger.info(f"[SMTP EMAIL] Successfully sent email to {masked_to} | ID: {msg_id}")
            return DeliveryResult(
                success=True,
                provider="smtp",
                provider_message_id=msg_id,
                response_payload=f'{{"status": "sent", "recipient": "{masked_to}"}}',
            )
        except Exception as exc:
            logger.error(f"Failed to send email to {masked_to}: {type(exc).__name__}")
            return DeliveryResult(
                success=False,
                provider="smtp",
                error_message=str(exc),
            )
