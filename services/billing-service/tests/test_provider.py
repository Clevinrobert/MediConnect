"""Tests for Payment Provider and Webhook verification."""

import hmac
import hashlib
import json
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from app.providers.mock_payment_provider import MockPaymentProvider
from app.core.config import settings


@pytest.mark.asyncio
async def test_mock_payment_provider_direct():
    provider = MockPaymentProvider()

    # Success charge
    res_succ = await provider.process_payment(
        amount=Decimal("100.00"),
        currency="USD",
        payment_method="credit_card",
    )
    assert res_succ.success is True
    assert res_succ.transaction_id.startswith("txn_mock_")

    # Fail charge
    res_fail = await provider.process_payment(
        amount=Decimal("100.00"),
        currency="USD",
        payment_method="credit_card",
        payment_token="tok_fail",
    )
    assert res_fail.success is False

    # Refund
    res_ref = await provider.process_refund(
        provider_transaction_id=res_succ.transaction_id,
        amount=Decimal("50.00"),
        reason="Test refund",
    )
    assert res_ref.success is True
    assert res_ref.refund_id.startswith("ref_mock_")


def test_webhook_signature_validation(client: TestClient):
    payload = json.dumps({"event": "payment.succeeded", "id": "evt_123"}).encode("utf-8")
    valid_sig = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    # Valid signature
    res_ok = client.post(
        "/api/v1/webhooks/payment",
        content=payload,
        headers={"X-Webhook-Signature": valid_sig, "Content-Type": "application/json"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["received"] is True

    # Invalid signature
    res_bad = client.post(
        "/api/v1/webhooks/payment",
        content=payload,
        headers={"X-Webhook-Signature": "bad_sig_12345", "Content-Type": "application/json"},
    )
    assert res_bad.status_code == 401

