"""Deterministic Mock Payment Provider for test and local development."""

import hmac
import hashlib
import json
import os
import uuid
from decimal import Decimal
from typing import Optional, Dict
from app.core.config import settings
from app.providers.base import BasePaymentProvider, PaymentResult, RefundResult


class MockPaymentProvider(BasePaymentProvider):
    # In-memory storage for provider-side idempotency tracking across client retries
    _processed_idempotency_keys: Dict[str, PaymentResult] = {}
    _transactions: Dict[str, PaymentResult] = {}

    @classmethod
    def clear_test_cache(cls):
        """Helper to reset provider state between isolated unit tests."""
        cls._processed_idempotency_keys.clear()
        cls._transactions.clear()

    def __init__(self, webhook_secret: Optional[str] = None, storage_path: Optional[str] = None):
        self.webhook_secret = webhook_secret or settings.PAYMENT_WEBHOOK_SECRET
        self.storage_path = storage_path
        if self.storage_path and os.path.exists(self.storage_path):
            self._load_from_storage()

    def _load_from_storage(self):
        if not self.storage_path or not os.path.exists(self.storage_path):
            return
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.get("idempotency_keys", {}).items():
                self._processed_idempotency_keys[k] = PaymentResult(
                    success=v["success"],
                    transaction_id=v["transaction_id"],
                    error_message=v.get("error_message"),
                    metadata=v.get("metadata", {}),
                )
            for k, v in data.get("transactions", {}).items():
                self._transactions[k] = PaymentResult(
                    success=v["success"],
                    transaction_id=v["transaction_id"],
                    error_message=v.get("error_message"),
                    metadata=v.get("metadata", {}),
                )
        except Exception:
            pass

    def _save_to_storage(self):
        if not self.storage_path:
            return
        try:
            data = {
                "idempotency_keys": {
                    k: {
                        "success": v.success,
                        "transaction_id": v.transaction_id,
                        "error_message": v.error_message,
                        "metadata": v.metadata,
                    }
                    for k, v in self._processed_idempotency_keys.items()
                },
                "transactions": {
                    k: {
                        "success": v.success,
                        "transaction_id": v.transaction_id,
                        "error_message": v.error_message,
                        "metadata": v.metadata,
                    }
                    for k, v in self._transactions.items()
                },
            }
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass

    async def process_payment(
        self,
        amount: Decimal,
        currency: str,
        payment_method: str,
        payment_token: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> PaymentResult:
        if self.storage_path:
            self._load_from_storage()

        # Check provider-side idempotency cache: prevent duplicate charges when same key is retried
        if idempotency_key and idempotency_key in self._processed_idempotency_keys:
            return self._processed_idempotency_keys[idempotency_key]

        # Predictable failure trigger
        if payment_token == "tok_fail" or amount <= 0:
            res = PaymentResult(
                success=False,
                transaction_id="",
                error_message="Card declined or invalid payment parameters",
            )
            if idempotency_key:
                self._processed_idempotency_keys[idempotency_key] = res
            if self.storage_path:
                self._save_to_storage()
            return res

        txn_id = f"txn_mock_{uuid.uuid4().hex[:16]}"
        res = PaymentResult(
            success=True,
            transaction_id=txn_id,
            metadata={"gateway": "mock_gateway", "auth_code": "MOCKAUTH123"},
        )
        if idempotency_key:
            self._processed_idempotency_keys[idempotency_key] = res
        self._transactions[txn_id] = res
        if self.storage_path:
            self._save_to_storage()
        return res

    async def get_payment_status(
        self,
        provider_transaction_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Optional[PaymentResult]:
        """Check status of previous payment on provider side without creating a new charge."""
        if self.storage_path:
            self._load_from_storage()
        if idempotency_key and idempotency_key in self._processed_idempotency_keys:
            return self._processed_idempotency_keys[idempotency_key]
        if provider_transaction_id and provider_transaction_id in self._transactions:
            return self._transactions[provider_transaction_id]
        return None

    async def process_refund(
        self,
        provider_transaction_id: str,
        amount: Decimal,
        reason: str,
    ) -> RefundResult:
        if not provider_transaction_id or amount <= 0:
            return RefundResult(
                success=False,
                refund_id="",
                error_message="Invalid refund parameters",
            )

        ref_id = f"ref_mock_{uuid.uuid4().hex[:16]}"
        return RefundResult(
            success=True,
            refund_id=ref_id,
        )

    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        if not signature or not self.webhook_secret:
            return False
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
