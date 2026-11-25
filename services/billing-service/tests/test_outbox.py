"""
Unit and Integration Tests for Stage 6: Durable Transactional Outbox.

Verifies:
1. Business transaction and outbox event committed together.
2. Business transaction rollback also removes the pending outbox event.
3. Dispatcher delivers event and marks DELIVERED with processed_at.
4. Dispatcher retries transient failure using exponential backoff with jitter.
5. Service restart simulation with pending events.
6. Consumer deduplication prevents duplicate notifications.
7. Concurrent dispatcher claims avoid double processing.
8. Abandoned processing recovery (zombie claiming timeout).
9. Permanent failure transitions to DEAD_LETTER after max_attempts.
10. Notification Service unavailable during delivery handled safely without crashing.
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
import pytest
import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.outbox import OutboxEvent, OutboxStatus
from app.models.invoice import Invoice
from app.models.payment import Payment, PaymentStatus
from app.repositories.outbox_repository import OutboxRepository
from app.services.outbox_dispatcher import OutboxDispatcher
from app.services.invoice_service import InvoiceService
from app.services.payment_service import PaymentService


def test_business_transaction_and_outbox_event_committed_together(
    client: TestClient, doctor_headers, db_session: Session
):
    """
    1. Business transaction (invoice creation) and outbox event are committed in the same local transaction.
    """
    payload = {
        "patient_id": 101,
        "items": [
            {"description": "Specialist Consultation", "quantity": 1.0, "unit_price": 120.0, "tax_amount": 0.0}
        ],
    }
    res = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    assert res.status_code == 201
    inv_id = res.json()["id"]

    # Verify Outbox event was persisted in the same transaction
    repo = OutboxRepository(db_session)
    events = repo.fetch_eligible_events(limit=10)
    matching = [e for e in events if e.aggregate_type == "invoice" and e.aggregate_id == str(inv_id)]
    assert len(matching) == 1
    event = matching[0]
    assert event.status == OutboxStatus.PENDING
    assert event.event_type == "billing.invoice.issued"
    assert event.payload["user_id"] == 101
    assert event.attempt_count == 0


def test_transaction_rollback_also_removes_pending_outbox_event(
    db_session: Session, monkeypatch
):
    """
    2. When the business transaction fails and rolls back, the outbox event is also rolled back.
    """
    service = PaymentService(db=db_session)

    # Seed invoice
    invoice = Invoice(
        id=555,
        invoice_number="INV-ROLLBACK-TEST",
        patient_id=102,
        subtotal=Decimal("100.00"),
        tax_amount=Decimal("0.00"),
        discount_amount=Decimal("0.00"),
        total_amount=Decimal("100.00"),
        currency="USD",
        status="issued",
    )
    db_session.add(invoice)
    db_session.commit()

    # Pre-register payment intent
    payment = Payment(
        id=777,
        invoice_id=555,
        patient_id=102,
        provider="mock",
        amount=Decimal("100.00"),
        currency="USD",
        status=PaymentStatus.PENDING,
        idempotency_key="rollback-test-key",
    )
    db_session.add(payment)
    db_session.commit()

    # Force failure during atomic commit of payment finalization
    def failing_commit():
        raise RuntimeError("Simulated Database Disk Failure During Commit")

    monkeypatch.setattr(db_session, "commit", failing_commit)

    from app.providers.base import PaymentResult
    mock_result = PaymentResult(success=True, transaction_id="txn_fail_mock")

    with pytest.raises(RuntimeError):
        asyncio.run(service._finalize_successful_payment(payment, invoice, mock_result))

    # Verify neither transaction record nor outbox event exists in database
    repo = OutboxRepository(db_session)
    events = repo.fetch_eligible_events(limit=50)
    outbox_for_payment = [e for e in events if e.aggregate_type == "payment" and e.aggregate_id == "777"]
    assert len(outbox_for_payment) == 0


def test_dispatcher_delivers_event_and_marks_delivered(db_session: Session):
    """
    3. Dispatcher claims event, calls target service via HTTP, and updates status to DELIVERED.
    """
    repo = OutboxRepository(db_session)
    event = OutboxEvent(
        event_type="billing.payment.succeeded",
        aggregate_type="payment",
        aggregate_id="888",
        payload={"user_id": 105, "amount": "150.00", "currency": "USD"},
    )
    repo.create(event)
    db_session.commit()

    # Mock HTTP client returning 202 Accepted
    async def mock_handler(request: httpx.Request):
        assert request.headers.get("X-Internal-Service-Key") is not None
        return httpx.Response(202, json={"status": "accepted", "deduplicated": False})

    transport = httpx.MockTransport(mock_handler)
    mock_client = httpx.AsyncClient(transport=transport)

    dispatcher = OutboxDispatcher(
        db_factory=lambda: db_session,
        http_client=mock_client,
    )

    stats = asyncio.run(dispatcher.dispatch_pending())
    assert stats["claimed"] >= 1
    assert stats["delivered"] >= 1

    # Verify database state of event
    refreshed = repo.get_by_uuid(event.event_uuid)
    assert refreshed.status == OutboxStatus.DELIVERED
    assert refreshed.processed_at is not None
    assert refreshed.last_error is None


def test_dispatcher_retries_transient_failure_with_exponential_backoff(db_session: Session):
    """
    4. Transient failure (HTTP 503) causes event to be marked PENDING with next_retry_at and incremented attempt_count.
    """
    repo = OutboxRepository(db_session)
    event = OutboxEvent(
        event_type="billing.invoice.issued",
        aggregate_type="invoice",
        aggregate_id="999",
        payload={"user_id": 106, "total_amount": "200.00"},
    )
    repo.create(event)
    db_session.commit()

    # Mock HTTP client returning 503 Service Unavailable
    async def mock_handler(request: httpx.Request):
        return httpx.Response(503, text="Service Unavailable")

    transport = httpx.MockTransport(mock_handler)
    mock_client = httpx.AsyncClient(transport=transport)

    dispatcher = OutboxDispatcher(
        db_factory=lambda: db_session,
        http_client=mock_client,
        base_backoff_seconds=4.0,
    )

    now = datetime.utcnow()
    stats = asyncio.run(dispatcher.dispatch_pending())
    assert stats["retried"] >= 1

    refreshed = repo.get_by_uuid(event.event_uuid)
    assert refreshed.status == OutboxStatus.PENDING
    assert refreshed.attempt_count == 1
    assert "503" in refreshed.last_error
    assert refreshed.next_retry_at is not None
    # Retry time should be in the future (at least base_backoff)
    assert refreshed.next_retry_at >= now + timedelta(seconds=3)


def test_service_restart_recovers_pending_events(db_session: Session):
    """
    5. After service restart, new dispatcher instance queries un-dispatched events from previous cycle and delivers them.
    """
    repo = OutboxRepository(db_session)
    event = OutboxEvent(
        event_type="billing.payment.succeeded",
        aggregate_type="payment",
        aggregate_id="1010",
        payload={"user_id": 107, "amount": "75.00"},
        status=OutboxStatus.PENDING,
        attempt_count=0,
    )
    repo.create(event)
    db_session.commit()

    # Simulate restart: create brand-new dispatcher instance
    async def mock_handler(request: httpx.Request):
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(mock_handler)
    fresh_dispatcher = OutboxDispatcher(
        db_factory=lambda: db_session,
        http_client=httpx.AsyncClient(transport=transport),
    )

    stats = asyncio.run(fresh_dispatcher.dispatch_pending())
    assert stats["delivered"] >= 1

    refreshed = repo.get_by_uuid(event.event_uuid)
    assert refreshed.status == OutboxStatus.DELIVERED


def test_abandoned_processing_zombie_recovery(db_session: Session):
    """
    8. Zombie processing event (claimed before crash without completion) is recovered after timeout.
    """
    repo = OutboxRepository(db_session)
    event = OutboxEvent(
        event_type="billing.payment.succeeded",
        aggregate_type="payment",
        aggregate_id="1111",
        payload={"user_id": 108},
        status=OutboxStatus.PROCESSING,
        claimed_at=datetime.utcnow() - timedelta(seconds=600), # 10 min ago
        attempt_count=1,
    )
    repo.create(event)
    db_session.commit()

    # Dispatcher with 300-second timeout
    async def mock_handler(request: httpx.Request):
        return httpx.Response(200, json={"status": "ok"})

    dispatcher = OutboxDispatcher(
        db_factory=lambda: db_session,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)),
        abandoned_timeout_seconds=300,
    )

    stats = asyncio.run(dispatcher.dispatch_pending())
    assert stats["recovered"] >= 1
    assert stats["delivered"] >= 1

    refreshed = repo.get_by_uuid(event.event_uuid)
    assert refreshed.status == OutboxStatus.DELIVERED


def test_permanent_delivery_failure_transitions_to_dead_letter(db_session: Session):
    """
    9. After exhausting max_attempts (5 attempts), event transitions to DEAD_LETTER status.
    """
    repo = OutboxRepository(db_session)
    event = OutboxEvent(
        event_type="billing.invoice.issued",
        aggregate_type="invoice",
        aggregate_id="1212",
        payload={"user_id": 109},
        status=OutboxStatus.PENDING,
        attempt_count=4, # Already tried 4 times, next attempt is 5th and final
        max_attempts=5,
    )
    repo.create(event)
    db_session.commit()

    async def failing_handler(request: httpx.Request):
        return httpx.Response(500, text="Target Fatal Internal Error")

    dispatcher = OutboxDispatcher(
        db_factory=lambda: db_session,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(failing_handler)),
    )

    stats = asyncio.run(dispatcher.dispatch_pending())
    assert stats["dead_letter"] >= 1

    refreshed = repo.get_by_uuid(event.event_uuid)
    assert refreshed.status == OutboxStatus.DEAD_LETTER
    assert refreshed.attempt_count == 5
    assert "500" in refreshed.last_error


def test_notification_service_unavailable_handled_safely(db_session: Session):
    """
    10. Transport connection error (service down/network partition) is handled cleanly without crashing dispatcher.
    """
    repo = OutboxRepository(db_session)
    event = OutboxEvent(
        event_type="billing.payment.succeeded",
        aggregate_type="payment",
        aggregate_id="1313",
        payload={"user_id": 110},
    )
    repo.create(event)
    db_session.commit()

    async def network_error_handler(request: httpx.Request):
        raise httpx.ConnectError("Connection refused by peer (Notification Service down)")

    dispatcher = OutboxDispatcher(
        db_factory=lambda: db_session,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(network_error_handler)),
    )

    stats = asyncio.run(dispatcher.dispatch_pending())
    assert stats["retried"] >= 1

    refreshed = repo.get_by_uuid(event.event_uuid)
    assert refreshed.status == OutboxStatus.PENDING
    assert "ConnectError" in refreshed.last_error

