"""Targeted Phase 7E Stage 2 Tests for Billing Atomicity and Transaction Boundaries."""

import asyncio
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError
from app.models.payment import Payment, PaymentStatus
from app.models.invoice import Invoice
from app.models.transaction import Transaction
from app.models.refund import Refund
from app.services.payment_service import PaymentService
from app.services.refund_service import RefundService
from app.providers.mock_payment_provider import MockPaymentProvider
from app.providers.base import PaymentResult


def _create_invoice(client: TestClient, doctor_headers, total=100.0) -> int:
    payload = {
        "patient_id": 25,
        "items": [
            {"description": "Atomicity Test Service", "quantity": 1.0, "unit_price": total, "tax_amount": 0.0}
        ],
    }
    res = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    assert res.status_code == 201
    return res.json()["id"]


def test_payment_atomicity_transaction_record_failure_rolls_back_payment_and_invoice(
    client: TestClient, doctor_headers, db_session: Session, monkeypatch
):
    """
    Failure Injection Test: Failure during Transaction ledger record creation.
    Expected:
    - Entire transaction is rolled back via db.rollback().
    - Payment is NOT finalized as 'succeeded'.
    - Invoice is NOT marked 'paid' or 'partially_paid'.
    - No orphaned transaction records exist in database.
    """
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    service = PaymentService(db=db_session)

    # Pre-register payment intent
    payment = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PROCESSING,
        payment_method="credit_card",
        idempotency_key="atomicity-fail-txn-001",
    )
    db_session.add(payment)
    db_session.commit()
    db_session.refresh(payment)

    invoice = db_session.query(Invoice).filter(Invoice.id == inv_id).first()

    # Inject failure when creating transaction ledger
    orig_add = db_session.add
    def failing_add(instance):
        if isinstance(instance, Transaction):
            raise OperationalError("Simulated DB Disk Full during Transaction write", params=None, orig=Exception())
        return orig_add(instance)

    monkeypatch.setattr(db_session, "add", failing_add)

    result = PaymentResult(success=True, transaction_id="txn_mock_atomic_123")
    with pytest.raises(OperationalError):
        asyncio.run(service._finalize_successful_payment(payment, invoice, result))

    # Verify atomic rollback: Payment must NOT be succeeded in DB
    refreshed_payment = db_session.query(Payment).filter(Payment.id == payment.id).first()
    assert refreshed_payment.status == PaymentStatus.PROCESSING

    # Verify atomic rollback: Invoice must NOT be paid in DB
    refreshed_invoice = db_session.query(Invoice).filter(Invoice.id == inv_id).first()
    assert refreshed_invoice.status == "issued"

    # Verify 0 transaction ledger records created
    txns = db_session.query(Transaction).filter(Transaction.invoice_id == inv_id).all()
    assert len(txns) == 0


def test_payment_atomicity_commit_failure_rolls_back_all(
    client: TestClient, doctor_headers, db_session: Session, monkeypatch
):
    """
    Failure Injection Test: Failure during final db.commit().
    Expected:
    - Entire unit of work rolls back cleanly.
    - Zero partial state persisted.
    """
    inv_id = _create_invoice(client, doctor_headers, total=150.0)
    service = PaymentService(db=db_session)

    payment = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("150.00"),
        currency="USD",
        status=PaymentStatus.PROCESSING,
        payment_method="credit_card",
        idempotency_key="atomicity-commit-fail-002",
    )
    db_session.add(payment)
    db_session.commit()
    db_session.refresh(payment)

    invoice = db_session.query(Invoice).filter(Invoice.id == inv_id).first()

    # Monkeypatch db.commit to simulate database connection loss during commit
    def failing_commit():
        raise OperationalError("Simulated Connection Abort during commit", params=None, orig=Exception())

    monkeypatch.setattr(db_session, "commit", failing_commit)

    result = PaymentResult(success=True, transaction_id="txn_mock_atomic_commit")
    with pytest.raises(OperationalError):
        asyncio.run(service._finalize_successful_payment(payment, invoice, result))

    # Verify all rolled back
    refreshed_payment = db_session.query(Payment).filter(Payment.id == payment.id).first()
    assert refreshed_payment.status == PaymentStatus.PROCESSING
    txns = db_session.query(Transaction).filter(Transaction.invoice_id == inv_id).all()
    assert len(txns) == 0


def test_refund_atomicity_failure_rolls_back_all(
    client: TestClient, doctor_headers, patient_headers, db_session: Session, monkeypatch
):
    """
    Failure Injection Test: Failure during Refund database transaction commit.
    Expected:
    - Refund is NOT persisted.
    - Transaction ledger entry is NOT persisted.
    - Payment refunded status is NOT updated.
    - Invoice paid_amount is NOT altered.
    """
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    # Complete payment first
    pay_res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 100.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert pay_res.status_code == 201
    payment_id = pay_res.json()["id"]

    refund_service = RefundService(db=db_session)

    # Monkeypatch db.commit during refund transaction
    orig_commit = db_session.commit
    first_commit = True
    def failing_commit():
        nonlocal first_commit
        if first_commit:
            first_commit = False
            raise OperationalError("Simulated DB lock timeout during refund commit", params=None, orig=Exception())
        return orig_commit()

    monkeypatch.setattr(db_session, "commit", failing_commit)

    with pytest.raises(OperationalError):
        asyncio.run(refund_service.process_refund(payment_id=payment_id, reason="Patient dissatisfaction"))

    # Verify rollback: Payment remains 'succeeded', NOT 'refunded'
    payment = db_session.query(Payment).filter(Payment.id == payment_id).first()
    assert payment.status == PaymentStatus.SUCCEEDED

    # Verify rollback: Zero successful refunds in DB
    refunds = db_session.query(Refund).filter(Refund.payment_id == payment_id).all()
    assert len(refunds) == 0

    # Verify rollback: Zero refund transactions in DB
    txns = db_session.query(Transaction).filter(
        Transaction.payment_id == payment_id,
        Transaction.transaction_type == "refund"
    ).all()
    assert len(txns) == 0

    # Verify invoice remains 'paid'
    invoice = db_session.query(Invoice).filter(Invoice.id == inv_id).first()
    assert invoice.status == "paid"


def test_retry_after_atomicity_rollback(
    client: TestClient, doctor_headers, patient_headers, db_session: Session, monkeypatch
):
    """
    Verify that after an atomic rollback caused by a transient database error,
    a subsequent retry recovers cleanly and finalizes without duplicate records.
    """
    inv_id = _create_invoice(client, doctor_headers, total=75.0)
    service = PaymentService(db=db_session)
    idem_key = "retry-after-atomic-rollback-003"

    # Step 1: First attempt triggers transient DB failure during finalization
    orig_commit = db_session.commit
    fail_once = True

    def transient_commit_failure():
        nonlocal fail_once
        if fail_once:
            fail_once = False
            raise OperationalError("Transient DB connection glitch", params=None, orig=Exception())
        return orig_commit()

    monkeypatch.setattr(db_session, "commit", transient_commit_failure)

    with pytest.raises(Exception):
        asyncio.run(
            service.process_payment(
                invoice_id=inv_id,
                amount=Decimal("75.00"),
                idempotency_key=idem_key,
            )
        )

    # Step 2: Remove failure monkeypatch (transient issue resolved)
    monkeypatch.setattr(db_session, "commit", orig_commit)

    # Step 3: Retry with the same idempotency key
    retry_payment = asyncio.run(
        service.process_payment(
            invoice_id=inv_id,
            amount=Decimal("75.00"),
            idempotency_key=idem_key,
        )
    )

    assert retry_payment.status == PaymentStatus.SUCCEEDED

    # Verify single transaction record in DB (no duplicates)
    txns = db_session.query(Transaction).filter(Transaction.invoice_id == inv_id).all()
    assert len(txns) == 1

    # Verify invoice is paid
    invoice = db_session.query(Invoice).filter(Invoice.id == inv_id).first()
    assert invoice.status == "paid"

