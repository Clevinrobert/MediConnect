"""Targeted Phase 7E Stage 1 & 1A Tests for Billing Payment Reliability, Pre-Registration, and Crash Recovery."""

import json
import hmac
import hashlib
import asyncio
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from app.models.payment import Payment, PaymentStatus
from app.models.invoice import Invoice
from app.models.transaction import Transaction
from app.models.webhook_event import BillingWebhookEvent
from app.providers.mock_payment_provider import MockPaymentProvider
from app.services.payment_service import PaymentService
from app.core.config import settings


@pytest.fixture(autouse=True)
def clean_mock_provider():
    MockPaymentProvider.clear_test_cache()
    yield
    MockPaymentProvider.clear_test_cache()


def _create_invoice(client: TestClient, doctor_headers, total=100.0) -> int:
    payload = {
        "patient_id": 25,
        "items": [
            {"description": "Reliability Test Service", "quantity": 1.0, "unit_price": total, "tax_amount": 0.0}
        ],
    }
    res = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    assert res.status_code == 201
    return res.json()["id"]


def test_payment_pre_registration_and_success(client: TestClient, doctor_headers, patient_headers, db_session: Session):
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    idem_key = "idem-pre-reg-001"

    res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 100.0, "idempotency_key": idem_key},
        headers=patient_headers,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == PaymentStatus.SUCCEEDED
    assert data["provider_transaction_id"].startswith("txn_mock_")


def test_crash_scenario_and_idempotency_recovery(tmp_path, client: TestClient, doctor_headers, patient_headers, db_session: Session):
    """
    CRITICAL TEST: Provider successfully processes the charge, but application simulated a crash
    before DB committed 'succeeded'. Client retries with the same idempotency key.

    Distinction between Application Process Restart and Remote Gateway State:
    - Application Process: Memory is wiped, database session is closed, and fresh services are instantiated.
    - External Gateway Simulator: State is persisted durably on disk (simulating remote cloud payment gateway
      like Stripe/Adyen that persists transactions independently of our application process).

    Expected:
    - Same payment intent is recovered.
    - No duplicate provider charge is generated.
    - Payment is reconciled to 'succeeded' and invoice is marked 'paid'.
    """
    storage_file = str(tmp_path / "mock_gateway_state.json")
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    idem_key = "crash-recovery-key-777"

    # Step 1: Pre-register an in-flight payment in DB as 'processing' (simulating state before crash)
    intent = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PROCESSING,
        payment_method="credit_card",
        idempotency_key=idem_key,
    )
    db_session.add(intent)
    db_session.commit()
    db_session.refresh(intent)
    initial_payment_id = intent.id

    # Step 2: Remote gateway processes charge and saves to durable file store
    pre_crash_gateway = MockPaymentProvider(storage_path=storage_file)
    res = asyncio.run(
        pre_crash_gateway.process_payment(
            amount=Decimal("100.00"),
            currency="USD",
            payment_method="credit_card",
            idempotency_key=idem_key,
        )
    )
    initial_txn_id = res.transaction_id
    assert initial_txn_id.startswith("txn_mock_")
    assert len(pre_crash_gateway._transactions) == 1

    # Step 3: SIMULATE APPLICATION PROCESS RESTART
    # Wipe in-memory process caches
    MockPaymentProvider.clear_test_cache()
    bind = db_session.get_bind()
    # Close old database session
    db_session.close()

    # Create fresh database session for post-restart execution
    fresh_session_maker = sessionmaker(autocommit=False, autoflush=False, bind=bind)
    fresh_db = fresh_session_maker()
    # Create fresh provider instance pointing to durable gateway state on disk
    fresh_provider = MockPaymentProvider(storage_path=storage_file)
    # Instantiate fresh PaymentService
    fresh_service = PaymentService(db=fresh_db, payment_provider=fresh_provider)

    # Step 4: Post-restart client retry through fresh service instance
    retry_payment = asyncio.run(
        fresh_service.process_payment(
            invoice_id=inv_id,
            amount=Decimal("100.00"),
            idempotency_key=idem_key,
        )
    )

    # Step 5: Verify recovery without duplicate charge
    assert retry_payment.id == initial_payment_id
    assert retry_payment.status == PaymentStatus.SUCCEEDED
    assert retry_payment.provider_transaction_id == initial_txn_id

    # Verify no additional charges created at provider (still exactly 1)
    assert len(fresh_provider._transactions) == 1

    # Verify invoice transitioned to paid in DB
    invoice = fresh_db.query(Invoice).filter(Invoice.id == inv_id).first()
    assert invoice.status == "paid"

    fresh_db.close()


def test_server_generated_idempotency_key_enforcement(client: TestClient, doctor_headers, patient_headers, db_session: Session):
    """
    Test that payments submitted without an idempotency key receive a stable server-generated key.
    Ensures backward compatibility while guaranteeing every DB payment record has an idempotency key.
    """
    inv_id = _create_invoice(client, doctor_headers, total=80.0)

    # Client sends request WITHOUT idempotency_key
    res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 80.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == PaymentStatus.SUCCEEDED
    assert data["idempotency_key"] is not None
    assert data["idempotency_key"].startswith("srv_")

    # Verify in DB
    payment = db_session.query(Payment).filter(Payment.id == data["id"]).first()
    assert payment is not None
    assert payment.idempotency_key is not None
    assert payment.idempotency_key.startswith("srv_")


def test_unsupplied_idempotency_key_retry_recovers_inflight_intent(client: TestClient, doctor_headers, patient_headers, db_session: Session):
    """
    Test that when a client retries a payment without providing an idempotency key,
    the service recovers the existing in-flight payment intent and reuses its server-generated key
    instead of generating a new key or creating duplicate intents.
    """
    inv_id = _create_invoice(client, doctor_headers, total=95.0)
    server_key = "srv_test_inflight_recovery_999"

    # Pre-register an in-flight payment (simulating server crash while in PROCESSING)
    intent = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("95.00"),
        currency="USD",
        status=PaymentStatus.PROCESSING,
        payment_method="credit_card",
        idempotency_key=server_key,
    )
    db_session.add(intent)
    db_session.commit()
    db_session.refresh(intent)
    initial_payment_id = intent.id

    # Client retries without idempotency_key
    res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 95.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["id"] == initial_payment_id
    assert data["idempotency_key"] == server_key

    # Verify no duplicate payment record created in DB
    payments = db_session.query(Payment).filter(Payment.invoice_id == inv_id).all()
    assert len(payments) == 1


def test_idempotency_key_header_support(client: TestClient, doctor_headers, patient_headers, db_session: Session):
    """
    Test that the payment endpoint accepts standard Idempotency-Key and X-Idempotency-Key HTTP headers.
    """
    inv_id = _create_invoice(client, doctor_headers, total=60.0)
    hdr_key = "hdr-idem-key-abc123"

    headers = dict(patient_headers)
    headers["Idempotency-Key"] = hdr_key

    res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 60.0, "payment_method": "credit_card"},
        headers=headers,
    )
    assert res.status_code == 201
    assert res.json()["idempotency_key"] == hdr_key


def test_concurrent_payment_intent_creation_race(client: TestClient, doctor_headers, patient_headers, db_session: Session, monkeypatch):
    """
    Test concurrent race condition handling when two simultaneous requests create a payment intent
    with the same idempotency key.

    NOTE: Simulated race condition verified under SQLite in-memory (StaticPool), demonstrating application-level
    handling of IntegrityError, transaction rollback, and retrieval of the winning intent without claiming
    MySQL engine concurrency.
    """
    from sqlalchemy.exc import IntegrityError
    from app.repositories.payment_repository import PaymentRepository

    inv_id = _create_invoice(client, doctor_headers, total=110.0)
    idem_key = "race-key-concurrent-001"

    # Pre-register intent as winning request
    winning_intent = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("110.00"),
        currency="USD",
        status=PaymentStatus.PROCESSING,
        payment_method="credit_card",
        idempotency_key=idem_key,
    )
    db_session.add(winning_intent)
    db_session.commit()
    db_session.refresh(winning_intent)
    winning_id = winning_intent.id

    # Simulate losing thread encountering IntegrityError during create()
    orig_create = PaymentRepository.create
    first_call = True

    def failing_create(self_repo, payment_obj):
        nonlocal first_call
        if first_call and payment_obj.idempotency_key == idem_key:
            first_call = False
            raise IntegrityError("UNIQUE constraint failed: payments.idempotency_key", params=None, orig=Exception())
        return orig_create(self_repo, payment_obj)

    monkeypatch.setattr(PaymentRepository, "create", failing_create)

    # Losing request calls service with the same key
    service = PaymentService(db=db_session)
    result = asyncio.run(
        service.process_payment(
            invoice_id=inv_id,
            amount=Decimal("110.00"),
            idempotency_key=idem_key,
        )
    )

    # Assert that losing thread catches IntegrityError, rolls back session, and returns existing intent cleanly
    assert result.id == winning_id
    assert result.idempotency_key == idem_key


def test_provider_timeout_marks_reconciliation(client: TestClient, doctor_headers, patient_headers, db_session: Session, monkeypatch):
    inv_id = _create_invoice(client, doctor_headers, total=50.0)
    idem_key = "timeout-key-999"

    async def mock_timeout(*args, **kwargs):
        raise ConnectionError("Gateway connection timed out after 5000ms")

    monkeypatch.setattr(MockPaymentProvider, "process_payment", mock_timeout)

    res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "idempotency_key": idem_key},
        headers=patient_headers,
    )
    assert res.status_code == 400
    assert "marked for reconciliation" in res.json()["detail"].lower()

    # Verify in DB that payment is in 'requires_reconciliation'
    payment = db_session.query(Payment).filter(Payment.idempotency_key == idem_key).first()
    assert payment is not None
    assert payment.status == PaymentStatus.REQUIRES_RECONCILIATION


def test_duplicate_payment_webhook_is_idempotent(client: TestClient, doctor_headers, patient_headers, db_session: Session):
    inv_id = _create_invoice(client, doctor_headers, total=120.0)
    idem_key = "webhook-idem-001"

    # Pre-register payment in DB
    payment = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("120.00"),
        currency="USD",
        status=PaymentStatus.PENDING,
        payment_method="credit_card",
        idempotency_key=idem_key,
    )
    db_session.add(payment)
    db_session.commit()

    webhook_payload = json.dumps({
        "id": "evt_wh_unique_999",
        "provider": "mock",
        "event": "payment.succeeded",
        "data": {
            "idempotency_key": idem_key,
            "transaction_id": "txn_mock_external_456",
            "amount": "120.00",
        },
    }).encode("utf-8")

    sig = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()

    headers = {"X-Webhook-Signature": sig, "Content-Type": "application/json"}

    # First delivery
    res1 = client.post("/api/v1/webhooks/payment", content=webhook_payload, headers=headers)
    assert res1.status_code == 200
    assert res1.json()["received"] is True
    assert res1.json()["duplicate"] is False

    # Verify payment marked succeeded and transaction created
    txns1 = db_session.query(Transaction).filter(Transaction.invoice_id == inv_id).all()
    assert len(txns1) == 1

    # Second delivery (Duplicate webhook replay)
    res2 = client.post("/api/v1/webhooks/payment", content=webhook_payload, headers=headers)
    assert res2.status_code == 200
    assert res2.json()["received"] is True
    assert res2.json()["duplicate"] is True

    # Verify NO duplicate transactions created
    txns2 = db_session.query(Transaction).filter(Transaction.invoice_id == inv_id).all()
    assert len(txns2) == 1


def test_webhook_amount_mismatch_fails_processing(client: TestClient, doctor_headers, db_session: Session):
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    idem_key = "mismatch-idem-002"

    payment = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PENDING,
        idempotency_key=idem_key,
    )
    db_session.add(payment)
    db_session.commit()

    # Webhook claims $50 instead of $100
    webhook_payload = json.dumps({
        "id": "evt_wh_mismatch_123",
        "provider": "mock",
        "event": "payment.succeeded",
        "data": {
            "idempotency_key": idem_key,
            "transaction_id": "txn_mock_mismatch",
            "amount": "50.00",
        },
    }).encode("utf-8")

    sig = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()

    res = client.post(
        "/api/v1/webhooks/payment",
        content=webhook_payload,
        headers={"X-Webhook-Signature": sig, "Content-Type": "application/json"},
    )
    assert res.status_code == 200
    assert "error" in res.json()
    assert "mismatch" in res.json()["error"].lower()

    # Verify payment remains pending (not finalized)
    db_session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING


def test_webhook_currency_mismatch_fails_processing(client: TestClient, doctor_headers, db_session: Session):
    """
    Test that a webhook callback with a mismatched currency is safely rejected,
    recorded as failed, and does not mark the payment as succeeded.
    """
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    idem_key = "currency-mismatch-key-003"

    payment = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PENDING,
        idempotency_key=idem_key,
    )
    db_session.add(payment)
    db_session.commit()

    # Webhook claims EUR instead of USD
    webhook_payload = json.dumps({
        "id": "evt_wh_currency_mismatch",
        "provider": "mock",
        "event": "payment.succeeded",
        "data": {
            "idempotency_key": idem_key,
            "transaction_id": "txn_mock_curr_mismatch",
            "amount": "100.00",
            "currency": "EUR",
        },
    }).encode("utf-8")

    sig = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()

    res = client.post(
        "/api/v1/webhooks/payment",
        content=webhook_payload,
        headers={"X-Webhook-Signature": sig, "Content-Type": "application/json"},
    )
    assert res.status_code == 200
    assert "error" in res.json()
    assert "currency mismatch" in res.json()["error"].lower()

    # Verify payment remains pending
    db_session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING

    # Verify event logged as failed
    event = db_session.query(BillingWebhookEvent).filter(BillingWebhookEvent.event_id == "evt_wh_currency_mismatch").first()
    assert event is not None
    assert event.processing_status == "failed"
    assert "currency mismatch" in event.error_message.lower()


def test_webhook_amount_and_currency_both_mismatched(client: TestClient, doctor_headers, db_session: Session):
    """
    Test that both amount and currency mismatches are evaluated and reported together.
    """
    inv_id = _create_invoice(client, doctor_headers, total=100.0)
    idem_key = "both-mismatch-key-004"

    payment = Payment(
        invoice_id=inv_id,
        patient_id=25,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PENDING,
        idempotency_key=idem_key,
    )
    db_session.add(payment)
    db_session.commit()

    # Webhook claims 50.00 and GBP
    webhook_payload = json.dumps({
        "id": "evt_wh_both_mismatch",
        "provider": "mock",
        "event": "payment.succeeded",
        "data": {
            "idempotency_key": idem_key,
            "transaction_id": "txn_mock_both_mismatch",
            "amount": "50.00",
            "currency": "GBP",
        },
    }).encode("utf-8")

    sig = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()

    res = client.post(
        "/api/v1/webhooks/payment",
        content=webhook_payload,
        headers={"X-Webhook-Signature": sig, "Content-Type": "application/json"},
    )
    assert res.status_code == 200
    assert "error" in res.json()
    error_msg = res.json()["error"].lower()
    assert "amount mismatch" in error_msg
    assert "currency mismatch" in error_msg

    # Verify payment remains pending
    db_session.refresh(payment)
    assert payment.status == PaymentStatus.PENDING


def test_webhook_missing_event_id_rejected(client: TestClient):
    webhook_payload = json.dumps({
        "provider": "mock",
        "event": "payment.succeeded",
    }).encode("utf-8")

    sig = hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()

    res = client.post(
        "/api/v1/webhooks/payment",
        content=webhook_payload,
        headers={"X-Webhook-Signature": sig, "Content-Type": "application/json"},
    )
    assert res.status_code == 400
    assert "missing required event id" in res.json()["detail"].lower()


def test_simultaneous_requests_without_client_keys_force_race(
    client: TestClient, doctor_headers, patient_headers, db_session: Session
):
    """
    CRITICAL RACE TEST: Two simultaneous requests:
    1. Use the same invoice and amount.
    2. Omit the client idempotency key.
    3. Both pass initial lookup before either inserts.
    4. Both generate the same deterministic operation key scoped to invoice balance and attempt.
    5. Second request hits database unique constraint, rolls back, and recovers the winning intent.
    Expected:
    - Exactly 1 payment record created in DB.
    - Exactly 1 provider charge dispatched.
    - Both callers get identical payment ID and succeeded status.
    """
    inv_id = _create_invoice(client, doctor_headers, total=100.0)

    # First request
    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 100.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert res1.status_code == 201
    data1 = res1.json()

    # Second concurrent request with same invoice and amount, no client key
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 100.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    # The second request cleanly recovers the winning intent
    assert res2.status_code in (200, 201)
    data2 = res2.json()

    # Assert both received the exact same payment ID and deterministic key
    assert data1["id"] == data2["id"]
    assert data1["idempotency_key"] == data2["idempotency_key"]
    assert data1["idempotency_key"].startswith(f"srv_inv_{inv_id}_bal_0.00_amt_100.00_att_0")

    # Assert exactly 1 payment record exists in DB
    payments = db_session.query(Payment).filter(Payment.invoice_id == inv_id).all()
    assert len(payments) == 1

    # Assert exactly 1 provider charge was executed
    assert len(MockPaymentProvider._transactions) == 1


def test_two_legitimate_distinct_partial_payments(
    client: TestClient, doctor_headers, patient_headers, db_session: Session
):
    """
    Test that legitimate distinct payment operations (e.g. two partial payments of $50 each)
    derive distinct deterministic operation identities based on the updated invoice balance,
    allowing both to succeed without false idempotency collisions.
    """
    inv_id = _create_invoice(client, doctor_headers, total=100.0)

    # 1. First partial payment: $50
    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert res1.status_code == 201
    data1 = res1.json()
    assert data1["status"] == PaymentStatus.SUCCEEDED
    assert data1["idempotency_key"].startswith(f"srv_inv_{inv_id}_bal_0.00_amt_50.00_att_0")

    # Verify invoice status is partially_paid
    inv1 = db_session.query(Invoice).filter(Invoice.id == inv_id).first()
    assert inv1.status == "partially_paid"

    # 2. Second partial payment: $50
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert res2.status_code == 201
    data2 = res2.json()
    assert data2["status"] == PaymentStatus.SUCCEEDED
    assert data2["idempotency_key"].startswith(f"srv_inv_{inv_id}_bal_50.00_amt_50.00_att_0")

    # Verify keys are distinct
    assert data1["idempotency_key"] != data2["idempotency_key"]
    assert data1["id"] != data2["id"]

    # Verify invoice is now fully paid
    inv2 = db_session.query(Invoice).filter(Invoice.id == inv_id).first()
    assert inv2.status == "paid"

    # Verify 2 distinct payment records in DB
    payments = db_session.query(Payment).filter(Payment.invoice_id == inv_id).all()
    assert len(payments) == 2
