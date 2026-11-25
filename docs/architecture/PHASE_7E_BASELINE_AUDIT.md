# Phase 7E Baseline Audit & Discovery Report
## Reliability, Financial Integrity & Distributed Systems Hardening

**Project:** MediConnect  
**Phase:** 7E (Stage 0 — Baseline & Discovery)  
**Local Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Git Base HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** November 2026  
**Auditor Roles:** Senior Backend Architect, Financial Systems Engineer, Database Reliability Engineer, Application Security Auditor  

---

## 1. Absolute Safety & Environment Verification

### 1.1 Cafe POS Protection (STRICT)
- **Status:** **COMPLETELY ISOLATED & UNTOUCHED.**
- Container: `cafe-cloud-postgres` (PostgreSQL 16) is verified running and healthy on host port `5432`.
- Compose File: `C:\Users\RIFA\OneDrive\Desktop\8it-cafe\deployment\docker-compose.yml` verified unmodified.
- No Docker commands (stop, restart, prune, volume purge) were executed.

### 1.2 Database Safety Invariant
- Port `3306` (Windows MySQL / MediConnect shared database) was **NOT** connected to.
- Zero DDL statements, migrations, table drops, or alterations have been executed against MySQL.
- All testing environments are strictly bound to in-memory SQLite (`StaticPool`).
- Django migration history (`0001_initial` through `0007_adminprofile`) remains completely intact.

### 1.3 Git State & Working Tree
- Current Branch: `feature/clinical-service`
- Current Commit HEAD: `655878e2b4c3e4d3e1847642b0a1293df474b127`
- Staged Changes: None (`git diff --cached` is empty).
- Tracked Modifications:
  - `services/appointment-service/src/api/v1/router.py` (includes internal appointments router)
  - `services/appointment-service/src/services/booking_service.py` (internal status transition method)
- Untracked Additions:
  - Architecture documentation in `docs/architecture/`
  - Extracted microservices: `services/clinical-service/`, `services/notification-service/`, `services/telehealth-service/`, `services/billing-service/`
  - Internal endpoint stub: `services/appointment-service/src/api/v1/internal_appointments.py`
- Git Safety: Zero `git reset`, `git clean`, `git restore`, rebase, or commit commands were run.

---

## 2. Seven Microservices Architecture Baseline

| Service Name | Port | Framework | Database Strategy | Status |
|---|:---:|---|---|:---:|
| **Identity Service** | 8001 | FastAPI | MySQL 8.4 (`users`, `admin_profiles`) | Extracted (31 tests pass) |
| **Patient & Provider Service** | 8002 | FastAPI | MySQL 8.4 (`patient_profiles`, `doctor_*`) | Extracted (43 tests pass) |
| **Appointment Service** | 8003 | FastAPI | MySQL 8.4 (`appointments`) | Extracted (53 pass, 11 skip) |
| **Clinical Service** | 8004 | FastAPI | MySQL 8.4 (`consultations`, `prescriptions`, etc.) | Extracted (64 tests pass) |
| **Notification Service** | 8005 | FastAPI | MySQL 8.4 (`notifications`) + SQLite logical | Extracted (33 tests pass) |
| **Telehealth Service** | 8006 | FastAPI | Logical models on SQLite (`telehealth_sessions`, etc.) | Extracted (15 tests pass) |
| **Billing Service** | 8007 | FastAPI | Logical models on SQLite (`invoices`, `payments`, etc.) | Extracted (15 tests pass) |

---

## 3. Detailed Audit of Phase 7E Core Areas

### 3.1 Billing Service: Payment Reliability & Crash Scenarios
- **File:** `services/billing-service/app/services/payment_service.py`
- **Current Flow:**
  1. Checks `idempotency_key` against DB: `existing = self.payment_repo.get_by_idempotency_key(idempotency_key)`.
  2. If none, calls `await self.provider.process_payment(...)`.
  3. If provider succeeds, instantiates `Payment(status="succeeded")` and calls `self.payment_repo.create(payment)`.
  4. Calls `self.transaction_repo.create(transaction)`.
  5. Updates invoice status to `paid` or `partially_paid`.
- **Confirmed Vulnerability (Crash Scenario):**
  - If the application crashes or suffers power failure immediately after step 2 (provider charged customer card), the database never records the payment.
  - Upon restart, the customer retries `POST /api/v1/payments/` with the same `idempotency_key`.
  - Step 1 returns `None` because the database rolled back / never committed.
  - Step 2 calls `provider.process_payment()` **a second time**. Because `MockPaymentProvider` (and naive external gateways) does not cache idempotency keys across requests, **a second charge is generated**.
- **Required Architecture Fix (Stage 1):**
  - **Pre-Registration:** Persist payment intent in state `PENDING` (or `PROCESSING`) with the `idempotency_key` *before* contacting the provider.
  - **Gateway Integration:** Pass the stable `idempotency_key` to the provider.
  - **Reconciliation State:** If provider outcome is unknown (network timeout), transition to `REQUIRES_RECONCILIATION` instead of blind retry or false failure.
  - **Retry Handling:** If an existing payment is found in `PENDING` or `REQUIRES_RECONCILIATION`, query provider status via `get_payment_status()` before executing any charge.

### 3.2 Billing Service: Database Atomicity
- **File:** `services/billing-service/app/services/payment_service.py`, `services/billing-service/app/repositories/`
- **Current Flow:**
  - `self.payment_repo.create(payment)` executes `self.db.commit()`.
  - `self.transaction_repo.create(transaction)` executes `self.db.commit()`.
  - `self.invoice_repo.update_status(invoice)` executes `self.db.commit()`.
- **Confirmed Vulnerability:**
  - Three distinct database commits occur sequentially.
  - A crash or database error between step 1 and step 2 leaves a payment recorded with no transaction ledger entry.
  - A crash between step 2 and step 3 leaves a payment and transaction recorded, but the invoice status remains `issued` (unpaid).
- **Required Architecture Fix (Stage 2):**
  - Consolidate all mutations within a single explicit SQLAlchemy transaction block (`with db.begin():`).
  - Eliminate internal `db.commit()` calls in repositories when operating in a multi-entity business transaction.

### 3.3 Billing Service: Refund Concurrency Protection
- **File:** `services/billing-service/app/services/refund_service.py`
- **Current Flow:**
  ```python
  payment = self.payment_repo.get_by_id(payment_id)
  existing_refunds = self.refund_repo.get_by_payment(payment_id)
  total_refunded = sum((r.amount for r in existing_refunds if r.status == "succeeded"), Decimal("0.00"))
  remaining = payment.amount - total_refunded
  if refund_amount > remaining: raise RefundException(...)
  ```
- **Confirmed Vulnerability (Race Condition):**
  - `self.payment_repo.get_by_id(payment_id)` issues an unshared `SELECT` without row locking.
  - If two admin sessions submit concurrent refund requests of $60 on a $100 payment:
    1. Thread A reads `total_refunded = 0`, remaining = $100.
    2. Thread B reads `total_refunded = 0`, remaining = $100.
    3. Thread A calls provider, succeeds, commits $60 refund.
    4. Thread B calls provider, succeeds, commits $60 refund.
    5. Result: $120 refunded on a $100 payment (**Over-refund defect**).
- **Required Architecture Fix (Stage 3):**
  - Use pessimistic locking on MySQL: `select(Payment).where(Payment.id == payment_id).with_for_update()`.
  - Calculate remaining balance inside the locked transaction.
  - In SQLite test environments (where row-level locks are simulated via table locks), document the MySQL verification limitation.

### 3.4 Financial Ledger: Claim Correction
- **Files:** `docs/architecture/BILLING_SERVICE_DESIGN.md`, `docs/architecture/BILLING_SERVICE_DATABASE_MAPPING.md`, `docs/architecture/PHASE_7_DATABASE_DESIGN.md`
- **Current State:** Architecture documentation claimed "Double-entry financial ledger accounting".
- **Code Reality:** `transactions` table contains:
  `id`, `transaction_uuid`, `payment_id`, `invoice_id`, `transaction_type`, `amount`, `currency`, `status`, `reference`, `created_at`.
- **Confirmed Gap:**
  - No chart of accounts.
  - No dual-entry `debit` and `credit` legs.
  - No balanced journal validation (`sum(debits) == sum(credits)`).
- **Required Fix (Stage 4):**
  - Formally reclassify the implementation as a **single-entry transaction audit history log**.
  - Update all documentation and API comments to eliminate false "double-entry" claims.
  - Document double-entry accounting as a future enterprise milestone.

### 3.5 Telehealth & Billing: Webhook Reliability & Replay Protection
- **Files:**
  - `services/telehealth-service/app/api/v1/webhooks.py`
  - `services/billing-service/app/api/v1/webhooks.py`
- **Current State:** Both webhook routes verify HMAC signatures and return `{"received": True}`, but do **not** persist external event IDs or check for duplicate deliveries.
- **Confirmed Vulnerability:**
  - An external gateway re-sending a webhook (e.g. on network retry) causes repeated event processing or false status churn.
  - Replayed webhooks cannot be audited or traced.
- **Required Architecture Fix (Stages 1 & 5):**
  - Introduce `BillingWebhookEvent` and `TelehealthWebhookEvent` persistent models with unique constraint `(provider, event_id)`.
  - Store receipt timestamp, processing status (`received`, `processed`, `duplicate`, `failed`), and error message.
  - Idempotently return 200 without re-executing state transitions for duplicate events.

### 3.6 Telehealth Service: Recording Privacy Boundary
- **Current Code Inspection:**
  - `app/models/telehealth_session.py`: No `recording_url` column.
  - `app/models/session_event.py`: No `RECORDING_STARTED` event enum.
  - Provider & API: Zero recording endpoints or provider methods.
- **Documentation Discrepancy:**
  - `TELEHEALTH_SERVICE_DESIGN.md` and `TELEHEALTH_SERVICE_DATABASE_MAPPING.md` listed `recording_url` and `RECORDING_STARTED` in forward-looking drafts.
- **Required Fix (Stage 5):**
  - Reconcile documentation to explicitly confirm that consultation recording is completely disabled and absent from the code.
  - Document the requirement that recording must never be added without explicit dual-party consent and regulatory approval.

### 3.7 Distributed Systems: Transactional Outbox Pattern
- **Current State:**
  - Clinical Service, Telehealth Service, and Billing Service call Notification Service via HTTP *after* the local database transaction commits.
- **Confirmed Vulnerability:**
  - If Notification Service or the network fails, the event is permanently lost.
  - Fire-and-forget in-memory HTTP dispatches provide no durable retry.
- **Required Architecture Fix (Stage 6):**
  - Design service-owned transactional outbox models:
    - `BillingOutboxEvent` (`billing_outbox_events`)
    - `TelehealthOutboxEvent` (`telehealth_outbox_events`)
    - `ClinicalOutboxEvent` (`clinical_outbox_events`)
  - Enforce atomic local commit: Domain Entity + Outbox Event committed together.
  - Design a durable background dispatcher with exponential backoff and jitter.
  - Maintain `WORKER_ENABLED=False` safety default.

### 3.8 Database Inventory & Migration Parity
- **Confirmed Table Breakdown:**
  - **14 Active Physical Tables** in transitional MySQL (originating from Django migrations `0001_initial` through `0006_add_notification_model` + `0007_adminprofile`).
  - **11 Logical Models** tested in SQLite (Notification: 3, Telehealth: 3, Billing: 5).
  - Plus new webhook and outbox models required for reliability.
  - Physical MySQL status for all new models: **NOT VERIFIED** (zero live DDL executed).

---

## 4. Confirmed Issues & File Path Matrix

| ID | Issue Description | Severity | Target File Paths | Proposed Minimal Fix |
|---|---|:---:|---|---|
| **ISS-01** | Payment crash between provider success & DB commit causes duplicate charge on retry | **HIGH** | `services/billing-service/app/services/payment_service.py`<br/>`services/billing-service/app/providers/base.py`<br/>`services/billing-service/app/providers/mock_payment_provider.py` | Pre-register payment intent as `pending`; pass idempotency key to provider; cache keys in mock provider; reconcile on retry. |
| **ISS-02** | Independent commits in payment, transaction, and invoice updates | **HIGH** | `services/billing-service/app/services/payment_service.py`<br/>`services/billing-service/app/repositories/*.py` | Consolidate multi-entity updates into a single atomic `with db.begin():` block. |
| **ISS-03** | Concurrent refund race condition can over-refund payment | **HIGH** | `services/billing-service/app/services/refund_service.py`<br/>`services/billing-service/app/repositories/payment_repository.py` | Add `with_for_update()` row locking on payment balance lookup. |
| **ISS-04** | Inaccurate "double-entry accounting" claim in docs | **MEDIUM** | `docs/architecture/BILLING_SERVICE_DESIGN.md`<br/>`docs/architecture/PHASE_7_FINAL_AUDIT.md` | Reclassify as single-entry transaction history log. |
| **ISS-05** | Telehealth webhooks lack persistent deduplication | **MEDIUM** | `services/telehealth-service/app/models/webhook_event.py`<br/>`services/telehealth-service/app/api/v1/webhooks.py` | Add `TelehealthWebhookEvent` model with unique constraint on `(provider, event_id)`. |
| **ISS-06** | Billing webhooks lack persistent deduplication | **MEDIUM** | `services/billing-service/app/models/webhook_event.py`<br/>`services/billing-service/app/api/v1/webhooks.py` | Add `BillingWebhookEvent` model with unique constraint on `(provider, event_id)`. |
| **ISS-07** | Inaccurate recording capability claims in docs | **LOW** | `docs/architecture/TELEHEALTH_SERVICE_DESIGN.md`<br/>`docs/architecture/TELEHEALTH_SERVICE_DATABASE_MAPPING.md` | Reconcile docs to confirm zero recording code exists. |
| **ISS-08** | Fire-and-forget cross-service HTTP notifications drop events on failure | **HIGH** | `docs/architecture/PHASE_7E_OUTBOX_DESIGN.md`<br/>`services/billing-service/app/models/outbox.py`<br/>`services/telehealth-service/app/models/outbox.py` | Design and implement service-owned transactional outbox tables and atomic event persistence. |
| **ISS-09** | Missing concurrency and crash-recovery automated tests | **HIGH** | `services/billing-service/tests/test_reliability.py`<br/>`services/telehealth-service/tests/test_webhooks.py` | Add isolated tests for crash recovery, duplicate webhooks, atomic rollback, and concurrent refunds. |

---

## 5. Existing Tests Baseline

Verified regression test execution across all seven services prior to Phase 7E changes:

| Service Name | Port | Passing Tests | Skipped Tests | Failed Tests |
|---|:---:|:---:|:---:|:---:|
| **Identity Service** | 8001 | 31 | 0 | 0 |
| **Patient & Provider Service** | 8002 | 43 | 0 | 0 |
| **Appointment Service** | 8003 | 53 | 11* | 0 |
| **Clinical Service** | 8004 | 64 | 0 | 0 |
| **Notification Service** | 8005 | 33 | 0 | 0 |
| **Telehealth Service** | 8006 | 15 | 0 | 0 |
| **Billing Service** | 8007 | 15 | 0 | 0 |
| **TOTAL** | | **254** | **11** | **0** |

*\*Note: 11 tests in Appointment Service are long-running concurrency daemon tests marked `@pytest.mark.skip`.*

---

## 6. Implementation Plan & Staging Order

Following user approval, Phase 7E will proceed through the sequential stages:
1. **Stage 1 — Billing Payment Reliability:** Pre-register payment intent, implement provider idempotency key tracking, add `BillingWebhookEvent` deduplication, and test provider success + crash recovery.
2. **Stage 2 — Billing Atomicity:** Refactor `PaymentService` to execute all entity writes within a single atomic SQLAlchemy transaction. Add rollback failure tests.
3. **Stage 3 — Refund Concurrency Protection:** Implement row locking (`with_for_update()`) on payment balance calculation during refund processing. Add concurrent refund test.
4. **Stage 4 — Financial Ledger Claim Correction:** Update documentation to truthfully describe the single-entry transaction log.
5. **Stage 5 — Telehealth Webhook Reliability:** Implement `TelehealthWebhookEvent` deduplication and replay protection. Reconcile recording privacy documentation.
6. **Stage 6 — Durable Outbox Architecture:** Design service-owned outbox models, atomic persistence, and documented recovery strategy.
7. **Stage 7 — Database Inventory:** Produce the reconciled 7-column table inventory matrix.
8. **Stage 8 — Security Review:** Verify PCI scoping, PII masking, and HMAC tokens.
9. **Stage 9 — Testing:** Run all new reliability tests + full 7-service regression suite.
10. **Stage 10 — Documentation & Final Report:** Generate all six required Phase 7E architecture documents and the final report.

---

## 7. Approval Gate & Stop Notice

In strict adherence to the Phase 7E instructions:
> **"Do not change code during this stage. Approval gate: Present the baseline audit and stop before implementation. Do not continue until the user approves."**

- **Stage 0 Baseline & Discovery is COMPLETE.**
- **Zero code modifications have been made.**
- **All existing files, Git state, and Cafe POS environment are intact.**
- **Awaiting user approval before proceeding to Stage 1.**

