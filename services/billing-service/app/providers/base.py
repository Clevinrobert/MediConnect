"""Abstract Base Payment Provider."""

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional, Dict, Any


class PaymentResult:
    def __init__(
        self,
        success: bool,
        transaction_id: str,
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.success = success
        self.transaction_id = transaction_id
        self.error_message = error_message
        self.metadata = metadata or {}


class RefundResult:
    def __init__(
        self,
        success: bool,
        refund_id: str,
        error_message: Optional[str] = None,
    ):
        self.success = success
        self.refund_id = refund_id
        self.error_message = error_message


class BasePaymentProvider(ABC):
    @abstractmethod
    async def process_payment(
        self,
        amount: Decimal,
        currency: str,
        payment_method: str,
        payment_token: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> PaymentResult:
        """Process a payment charge."""
        pass

    @abstractmethod
    async def get_payment_status(
        self,
        provider_transaction_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Optional[PaymentResult]:
        """Retrieve status of a previous payment attempt by transaction ID or idempotency key."""
        pass

    @abstractmethod
    async def process_refund(
        self,
        provider_transaction_id: str,
        amount: Decimal,
        reason: str,
    ) -> RefundResult:
        """Process a refund for a previous transaction."""
        pass

    @abstractmethod
    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        """Verify webhook authenticity."""
        pass
