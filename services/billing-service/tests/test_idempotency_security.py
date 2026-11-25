"""
Targeted Phase 7E Stage 1B Tests: Payment Idempotency Security & Parameter Isolation.
Verifies cross-tenant data isolation, parameter validation (amount, currency, invoice, user),
and concurrency IntegrityError recovery protection.
"""

import asyncio
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.payment import Payment, PaymentStatus
from app.models.invoice import Invoice
from app.services.payment_service import PaymentService
from app.core.exceptions import IdempotencyConflictException, UnauthorizedAccessException
from app.repositories.payment_repository import PaymentRepository


def _create_invoice(client: TestClient, doctor_headers, patient_id=25, total=100.0) -> int:
    payload = {
        "patient_id": patient_id,
        "items": [
            {"description": "Consultation", "quantity": 1.0, "unit_price": total, "tax_amount": 0.0}
        ],
    }
    res = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    assert res.status_code == 201
    return res.json()["id"]


def test_user_a_and_user_b_same_key_isolation(
    client: TestClient, doctor_headers, patient_headers, other_patient_headers, db_session: Session
):
    """
    Scenarios 1, 2, 3, 4:
    1. User A (patient 25) submits payment for Invoice A with key 'shared-client-key-100'.
    2. User B (patient 99) submits the same key for Invoice B.
    3. User B cannot retrieve User A's payment.
    4. User B cannot retrieve User A's payment ID, invoice ID, amount, or status.
    Expected: User B's request receives HTTP 409 Conflict with zero leakage of User A's data.
    """
    key = "shared-client-key-100"
    inv_a = _create_invoice(client, doctor_headers, patient_id=25, total=100.0)
    inv_b = _create_invoice(client, doctor_headers, patient_id=99, total=50.0)

    # 1. User A pays Invoice A
    res_a = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_a, "amount": 100.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res_a.status_code == 201
    data_a = res_a.json()
    assert data_a["status"] == "succeeded"
    assert data_a["invoice_id"] == inv_a
    assert data_a["patient_id"] == 25
    pay_id_a = data_a["id"]

    # 2. User B attempts to use the same key for Invoice B
    res_b = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_b, "amount": 50.0, "idempotency_key": key},
        headers=other_patient_headers,
    )
    # 3 & 4. User B is rejected with 409 Conflict, disclosing zero payment info of User A
    assert res_b.status_code == 409
    detail = res_b.json()["detail"].lower()
    assert "conflict" in detail or "different" in detail

    # Assert User B did NOT receive User A's payment details
    body_b = res_b.json()
    assert "id" not in body_b
    assert "invoice_id" not in body_b
    assert "amount" not in body_b
    assert "patient_id" not in body_b
    assert f'"invoice_id": {inv_a}' not in res_b.text


def test_same_user_same_invoice_same_parameters_replay_succeeds(
    client: TestClient, doctor_headers, patient_headers
):
    """
    Scenario 5:
    Same user, same invoice, same key, and same parameters returns the existing payment idempotently.
    """
    key = "valid-replay-key-200"
    inv_id = _create_invoice(client, doctor_headers, patient_id=25, total=80.0)

    # First attempt
    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 80.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res1.status_code == 201
    pay_id1 = res1.json()["id"]

    # Idempotent replay
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 80.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res2.status_code == 201
    assert res2.json()["id"] == pay_id1
    assert res2.json()["amount"] == "80.00"


def test_same_key_different_amount_rejected_409(
    client: TestClient, doctor_headers, patient_headers
):
    """
    Scenario 6:
    Reusing the same idempotency key with a different amount returns HTTP 409 Conflict.
    """
    key = "mismatched-amount-key-300"
    inv_id = _create_invoice(client, doctor_headers, patient_id=25, total=150.0)

    # 1. First payment of $50
    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res1.status_code == 201

    # 2. Replay with same key but amount $100
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 100.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res2.status_code == 409
    assert "amount" in res2.json()["detail"].lower()


def test_same_key_different_invoice_same_user_rejected_409(
    client: TestClient, doctor_headers, patient_headers
):
    """
    Scenario 7:
    Same user reusing the same key for a different invoice returns HTTP 409 Conflict.
    """
    key = "same-user-diff-inv-key-400"
    inv_1 = _create_invoice(client, doctor_headers, patient_id=25, total=60.0)
    inv_2 = _create_invoice(client, doctor_headers, patient_id=25, total=60.0)

    # Pay Invoice 1
    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_1, "amount": 60.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res1.status_code == 201

    # Try to reuse key on Invoice 2
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_2, "amount": 60.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res2.status_code == 409
    assert "different invoice" in res2.json()["detail"].lower()


def test_same_key_different_currency_rejected_409(
    client: TestClient, doctor_headers, patient_headers
):
    """
    Scenario 8:
    Reusing the same key with a different currency returns HTTP 409 Conflict.
    """
    key = "currency-mismatch-key-500"
    inv_id = _create_invoice(client, doctor_headers, patient_id=25, total=75.0)

    # Pay in default USD
    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 75.0, "idempotency_key": key, "currency": "USD"},
        headers=patient_headers,
    )
    assert res1.status_code == 201

    # Replay with EUR
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 75.0, "idempotency_key": key, "currency": "EUR"},
        headers=patient_headers,
    )
    assert res2.status_code == 409
    assert "currency" in res2.json()["detail"].lower()


def test_unauthorized_invoice_access_rejected_before_idempotency_lookup(
    client: TestClient, doctor_headers, patient_headers, other_patient_headers
):
    """
    Scenario 9:
    Unauthorized invoice access is rejected (HTTP 403) before idempotency lookup can disclose payment info.
    """
    key = "probe-other-invoice-key-600"
    inv_a = _create_invoice(client, doctor_headers, patient_id=25, total=100.0)

    # User A pays Invoice A
    res_a = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_a, "amount": 100.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res_a.status_code == 201

    # User B (patient 99) attempts to query/pay Invoice A using User A's key
    res_b = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_a, "amount": 100.0, "idempotency_key": key},
        headers=other_patient_headers,
    )
    # Rejected with 403 Forbidden upfront
    assert res_b.status_code == 403
    assert "another patient" in res_b.json()["detail"].lower()


def test_concurrent_integrity_error_recovery_cannot_leak_foreign_payment(
    db_session: Session, monkeypatch
):
    """
    Scenarios 10 & 11:
    Concurrent requests hit IntegrityError on insert race.
    IntegrityError recovery must re-validate ownership and parameters,
    and must NEVER return another user's or another invoice's payment intent.
    """
    service = PaymentService(db=db_session)
    idem_key = "race-foreign-key-700"

    # Seed existing payment for User A on Invoice 1
    existing_pay = Payment(
        invoice_id=1,
        patient_id=25,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PROCESSING,
        idempotency_key=idem_key,
    )
    db_session.add(existing_pay)
    db_session.commit()

    # User B arrives for Invoice 2 with the same key and encounters race conflict
    # Setup Invoice 2 in DB
    inv_2 = Invoice(
        id=2,
        invoice_number="INV-2026-000002",
        patient_id=99,
        subtotal=Decimal("50.00"),
        tax_amount=Decimal("0.00"),
        discount_amount=Decimal("0.00"),
        total_amount=Decimal("50.00"),
        currency="USD",
        status="issued",
    )
    db_session.add(inv_2)
    db_session.commit()

    # Monkeypatch create to simulate winning/losing race IntegrityError
    def failing_create(self_repo, payment_obj):
        raise IntegrityError("UNIQUE constraint failed: payments.idempotency_key", params=None, orig=Exception())

    monkeypatch.setattr(PaymentRepository, "create", failing_create)

    # User B processes payment
    with pytest.raises(IdempotencyConflictException) as exc_info:
        asyncio.run(
            service.process_payment(
                invoice_id=2,
                amount=Decimal("50.00"),
                idempotency_key=idem_key,
            )
        )

    assert "conflict" in str(exc_info.value.detail).lower()

