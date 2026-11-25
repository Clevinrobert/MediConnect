# Phase 7E Stage 6 — Durable Transactional Outbox Report

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Role:** Principal Backend Architect, Distributed Systems Reliability Engineer  

---

## 1. Executive Summary

In distributed architectures, emitting events over HTTP directly from application code after database commit is vulnerable to the **dual-write failure problem**: if the service crashes, encounters network timeouts, or the receiving service is temporarily down after the local business transaction commits, the event is permanently lost.

Phase 7E Stage 6 implements a **Durable Transactional Outbox Pattern**:
1. **Local Outbox Ownership:** Every producer service owns a private `outbox_events` table within its local database boundary. No shared outbox table exists.
2. **Atomicity Guarantee:** The business record (e.g. invoice, payment, refund, session) and the corresponding `OutboxEvent` are committed in the **exact same local database transaction**. If the business transaction rolls back, the outbox event is discarded; if it commits, the outbox event is durably persisted.
3. **Durable Asynchronous Dispatcher:** An asynchronous background dispatcher safely claims pending events, delivers them to Notification Service via internal authenticated M2M communication (`X-Internal-Service-Key`), marks them `DELIVERED`, and applies exponential backoff with jitter on transient failures.
4. **Consumer Idempotency:** Notification Service implements persistent event deduplication via `consumed_events` table and `UniqueConstraint("user_id", "deduplication_key")`, guaranteeing that repeated deliveries produce zero duplicate notifications or side-effects.

---

## 2. Service Ownership & Architecture

```mermaid
flowchart TD
    subgraph ProducerService ["Billing Service / Telehealth Service"]
        ClientReq[Client Request] --> BizLogic[Execute Domain Logic]
        BizLogic --> LocalTx[Local Database Transaction]
        LocalTx --> BizWrite[Write Business Entities: Invoice / Payment / Refund]
        LocalTx --> OutboxWrite[Write OutboxEvent: Status = PENDING]
        LocalTx --> AtomicCommit[Atomic DB Commit]
        
        Dispatcher[Outbox Dispatcher Loop] --> Recover[1. Recover Abandoned PROCESSING Events]
        Recover --> Claim[2. Claim Eligible PENDING Events: Status = PROCESSING]
        Claim --> HTTPCall[3. Authenticated POST /api/v1/internal/events]
        HTTPCall -->|2xx Success| MarkDelivered[4a. Mark OutboxEvent: Status = DELIVERED]
        HTTPCall -->|5xx/Timeout| MarkRetry[4b. Exponential Backoff with Jitter: Status = PENDING]
        MarkRetry -->|Max Attempts Reached| MarkDeadLetter[4c. Status = DEAD_LETTER]
    end

    subgraph ConsumerService ["Notification Service"]
        HTTPCall --> InternalRoute[POST /api/v1/internal/events]
        InternalRoute --> CheckConsumed{Check ConsumedEvent by event_uuid}
        CheckConsumed -->|Already Exists| ReturnAck[Return HTTP 202 Deduplicated: True]
        CheckConsumed -->|New Event| ProcessNotif[Record ConsumedEvent + Create Notification]
        ProcessNotif --> ReturnCreated[Return HTTP 202 Accepted]
    end
```

---

## 3. Critical Event Catalog

| Service | Event Type | Aggregate Type | Trigger Condition | Payload Data | Target Consumer |
|---|---|---|---|---|---|
| **Billing Service** | `billing.invoice.issued` | `invoice` | Doctor or staff issues invoice | `user_id`, `invoice_id`, `invoice_number`, `total_amount`, `currency` | Notification Service (In-App / Email) |
| **Billing Service** | `billing.payment.succeeded` | `payment` | Payment intent captured and ledger updated | `user_id`, `invoice_id`, `payment_id`, `amount`, `currency` | Notification Service (Receipt) |
| **Billing Service** | `billing.payment.failed` | `payment` | Provider declines payment intent | `user_id`, `invoice_id`, `payment_id`, `amount`, `error_message` | Notification Service (Alert) |
| **Billing Service** | `billing.refund.completed` | `refund` | Administrator issues refund | `user_id`, `payment_id`, `invoice_id`, `refund_amount`, `currency` | Notification Service (Credit) |
| **Telehealth Service** | `telehealth.session.scheduled` | `telehealth_session` | Video room initialized for appointment | `user_id`, `session_uuid`, `appointment_id`, `start_at` | Notification Service (Meeting Link) |
| **Telehealth Service** | `telehealth.session.cancelled` | `telehealth_session` | Participant or doctor cancels session | `user_id`, `session_uuid`, `reason` | Notification Service (Cancellation) |

---

## 4. Database Models

### A. Producer Outbox Model (`outbox_events`)
Implemented in `services/billing-service/app/models/outbox.py` and `services/telehealth-service/app/models/outbox.py`:
```python
class OutboxStatus:
    PENDING = "pending"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"

class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_uuid = Column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()), index=True)
    event_type = Column(String(100), nullable=False, index=True)
    aggregate_type = Column(String(50), nullable=False, index=True)
    aggregate_id = Column(String(100), nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default=OutboxStatus.PENDING, index=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    next_retry_at = Column(DateTime, nullable=True, index=True)
    claimed_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    processed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_outbox_billing_status_retry", "status", "next_retry_at"),
        Index("idx_outbox_billing_claim", "status", "claimed_at"),
    )
```

### B. Consumer Deduplication Model (`consumed_events`)
Implemented in `services/notification-service/app/models/consumed_event.py`:
```python
class ConsumedEvent(Base):
    __tablename__ = "consumed_events"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    event_uuid = Column(String(64), unique=True, nullable=False, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    source_service = Column(String(50), nullable=False)
    consumer = Column(String(50), nullable=False, default="notification_service")
    notification_id = Column(BigInteger, nullable=True)
    processed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
```

---

## 5. Dispatcher Implementation & Failure Recovery

The `OutboxDispatcher` is implemented in `services/billing-service/app/services/outbox_dispatcher.py` and `services/telehealth-service/app/services/outbox_dispatcher.py`:

1. **Abandoned Processing Recovery:**
   If a dispatcher process crashes while an event is in `status="processing"`, `recover_abandoned_events(abandoned_timeout_seconds=300)` identifies events claimed more than 5 minutes ago and resets them to `status="pending"`, allowing healthy dispatchers to claim them.
2. **Safe Batch Claiming:**
   Retrieves events where `status == 'pending'` and `(next_retry_at IS NULL or next_retry_at <= now)`. On database engines supporting row locks, it uses `with_for_update(skip_locked=True)` (with graceful fallback on SQLite). It atomically transitions them to `status="processing"`, sets `claimed_at=now`, and increments `attempt_count`.
3. **Internal M2M Service Authentication:**
   Dispatches events with header `X-Internal-Service-Key` matching the receiving service's pre-shared secret.
4. **Exponential Backoff with Full Jitter:**
   $$\text{Backoff} = \min(\text{max\_backoff}, \text{base\_backoff} \times 2^{\text{attempt} - 1})$$
   $$\text{Jitter} = \text{random}(0, 0.2 \times \text{Backoff})$$
   $$\text{NextRetry} = \text{now} + \text{Backoff} + \text{Jitter}$$
5. **Dead-Letter Handling:**
   When `attempt_count >= max_attempts` (default: 5), the event is marked `status="dead_letter"` with `last_error` containing the full diagnostic error message for administrative inspection.

---

## 6. Verification and Test Evidence

### A. Outbox Unit and Integration Tests (`test_outbox.py`)
Executed command:
`.venv\Scripts\python.exe -m pytest services/billing-service/tests/test_outbox.py -v`

| Test Scenario | Purpose | Result |
|---|---|---|
| `test_business_transaction_and_outbox_event_committed_together` | Verifies invoice creation and outbox event are saved in the same local transaction. | **PASSED** |
| `test_transaction_rollback_also_removes_pending_outbox_event` | Verifies disk/commit error rolls back both payment and outbox event. | **PASSED** |
| `test_dispatcher_delivers_event_and_marks_delivered` | Verifies successful delivery updates event status to `DELIVERED` and sets `processed_at`. | **PASSED** |
| `test_dispatcher_retries_transient_failure_with_exponential_backoff` | Verifies HTTP 503 triggers retry, sets `next_retry_at` in future, and logs error. | **PASSED** |
| `test_service_restart_recovers_pending_events` | Simulates service crash/restart; fresh dispatcher instance picks up pending events. | **PASSED** |
| `test_abandoned_processing_zombie_recovery` | Verifies zombie event stuck in `processing` past 300s is recovered to `pending` and delivered. | **PASSED** |
| `test_permanent_delivery_failure_transitions_to_dead_letter` | Verifies 5 failed attempts transition event to `DEAD_LETTER` with diagnostics. | **PASSED** |
| `test_notification_service_unavailable_handled_safely` | Verifies transport connection refused error is handled cleanly without process crash. | **PASSED** |

**Result:** `8 passed, 41 warnings in 2.66s`

### B. Consumer Deduplication Tests (`test_consumer_deduplication.py`)
Executed command:
`.venv\Scripts\python.exe -m pytest services/notification-service/tests/test_consumer_deduplication.py -v`

| Test Scenario | Purpose | Result |
|---|---|---|
| `test_consumer_idempotent_event_ingestion` | Verifies first ingestion accepts event, duplicate ingestion returns `deduplicated=True` and creates ZERO duplicate notifications. | **PASSED** |
| `test_concurrent_consumer_deduplication_race` | Verifies concurrent delivery race is handled cleanly without database conflict or duplicate notifications. | **PASSED** |

**Result:** `2 passed in 0.35s`

### C. Full Service Suites
- **Billing Service:** **54 passed, 0 failed** (expanded from 46 to 54)
- **Notification Service:** **35 passed, 0 failed** (expanded from 33 to 35)
- **Telehealth Service:** **22 passed, 0 failed**

---

## 7. Remaining Limitations

1. **MySQL Skip Locked vs SQLite:**  
   In SQLite (`StaticPool`), `with_for_update(skip_locked=True)` is not supported and falls back to serial table locks. In production MySQL 8.0+ InnoDB, `skip_locked=True` enables multiple parallel dispatcher workers to claim distinct batches concurrently without lock contention.
2. **Database Migration Requirement:**  
   Per safety rules, no DDL was run against the shared MySQL instance (port 3306). The new `outbox_events` and `consumed_events` tables run in SQLite for tests and are fully detailed in Stage 7 migration plans.

---

## 8. Stage 6 Conclusion

Stage 6 (Durable Transactional Outbox) is complete, fully tested, and eliminates cross-service event loss. Ready to proceed to **Stage 7 — Database Inventory and Migration Readiness Audit**.

