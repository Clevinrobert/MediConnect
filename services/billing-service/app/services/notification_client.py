"""HTTP client for Notification Service integration."""

from typing import Optional, Dict, Any
from decimal import Decimal
import httpx
from app.core.config import settings
from app.core.logging import logger


class NotificationServiceClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 5.0):
        self.base_url = (base_url or settings.NOTIFICATION_SERVICE_URL).rstrip("/")
        self.timeout = timeout
        self.internal_key = settings.INTERNAL_SERVICE_KEY

    async def send_invoice_notification(
        self,
        recipient_id: int,
        invoice_number: str,
        total_amount: Decimal,
        currency: str = "USD",
    ) -> bool:
        """Send notification when a new invoice is issued."""
        payload = {
            "recipient_id": recipient_id,
            "type": "billing_invoice",
            "title": f"New Invoice Issued: {invoice_number}",
            "message": f"Your invoice {invoice_number} for {currency} {total_amount:.2f} is ready for review.",
            "data": {
                "invoice_number": invoice_number,
                "total_amount": str(total_amount),
                "currency": currency,
            },
        }
        return await self._send_notification(payload)

    async def send_receipt_notification(
        self,
        recipient_id: int,
        invoice_number: str,
        amount_paid: Decimal,
        currency: str = "USD",
    ) -> bool:
        """Send receipt notification upon successful payment."""
        payload = {
            "recipient_id": recipient_id,
            "type": "payment_receipt",
            "title": f"Payment Receipt: {invoice_number}",
            "message": f"Thank you! Payment of {currency} {amount_paid:.2f} for invoice {invoice_number} was successfully received.",
            "data": {
                "invoice_number": invoice_number,
                "amount_paid": str(amount_paid),
                "currency": currency,
            },
        }
        return await self._send_notification(payload)

    async def _send_notification(self, payload: Dict[str, Any]) -> bool:
        url = f"{self.base_url}/api/v1/notifications"
        headers = {"X-Internal-Service-Key": self.internal_key}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload, headers=headers)
                return response.status_code in (200, 201)
        except Exception as e:
            logger.warning(f"Notification Service dispatch failed (non-blocking): {str(e)}")
            return False

