# Phase 7E Stage 1A — Final Payment Idempotency Concurrency Report

## 1. Executive Summary

Phase 7E Stage 1A addressed the remaining edge-case concurrency scenario identified during independent review: **missing-key concurrency**, wherein multiple simultaneous client payment requests for the same invoice omit the `idempotency_key` parameter.

In standard systems, omitting an idempotency key can cause each thread or process to generate a unique random UUID (or timestamp), allowing concurrent duplicate charges to bypass uniqueness constraints and double-charge the patient.

Under Stage 1A, deterministic operation identity was implemented and verified. Both requests deterministically derive the identical operation key based on the invoice context, state, and attempt sequence. The database-level unique constraint rejects the duplicate insert, triggers a clean session rollback, and recovers the winning payment intent without raising an HTTP 500 error or executing duplicate provider transactions.

---

## 2. Technical Implementation

### 2.1 Deterministic Operation Key Derivation
File: `services/billing-service/app/services/payment_service.py`

When no client `idempotency_key` is supplied and no in-flight intent is found:
```python
existing_payments = self.payment_repo.get_by_invoice(invoice.id)
total_paid = sum(
    (p.amount for p in existing_payments if p.status == PaymentStatus.SUCCEEDED),
    Decimal("0.00"),
)
failed_count = sum(1 for p in existing_payments if p.status == PaymentStatus.FAILED)
idempotency_key = (
    f"srv_inv_{invoice.id}_bal_{total_paid:.2f}_amt_{amount:.2f}_att_{failed_count}"
)
```

**Properties of this derivation:**
1. **Deterministic across threads**: Two simultaneous requests for the same invoice, with the same amount and initial invoice state, compute the identical string `srv_inv_{id}_bal_{total_paid}_amt_{amount}_att_{failed_count}`.
2. **Partial payment safe**: If an invoice has a remaining balance and receives legitimate successive partial payments (e.g. $50 followed by $100), the first payment increases `total_paid` from `0.00` to `50.00`. The second payment automatically derives a distinct key (`..._bal_50.00_amt_100.00_att_0`) without false collision.
3. **Retry-safe on failure**: If an initial attempt fails at the provider and is marked `failed`, `failed_count` increments, yielding a new key (`..._att_1`) for legitimate user re-attempts.

### 2.2 Database Uniqueness & Race Resolution
When two concurrent requests attempt to insert the pre-registered `Payment` intent:
1. Thread A executes `INSERT INTO payments (idempotency_key, ...)` and succeeds.
2. Thread B executes `INSERT INTO payments (idempotency_key, ...)` and triggers `IntegrityError` due to the database `UNIQUE (idempotency_key)` constraint.
3. Thread B catches `IntegrityError`, executes `self.db.rollback()`, and retrieves the winning intent from `self.payment_repo.get_by_idempotency_key(idempotency_key)`.
4. If Thread A has already finalized the payment as `succeeded`, Thread B returns it immediately. If Thread A is currently in-flight, Thread B returns the registered intent without triggering a second provider charge.

### 2.3 Idempotent Replay for Paid Invoices
If an invoice is already in `paid` or `void` status, `PaymentService` inspects existing payments on the invoice. If a payment with matching amount and `succeeded` status already exists, it is returned as an idempotent replay rather than throwing an HTTP 400 rejection.

---

## 3. Automated Test Verification

Location: `services/billing-service/tests/test_reliability.py`

### 3.1 `test_simultaneous_requests_without_client_keys_force_race`
- Simulates two rapid requests to `POST /api/v1/payments/` for the same invoice with **no** idempotency key provided.
- Verifies that both requests return HTTP 201.
- Verifies that both responses return the **exact same payment ID** (`pay_id_1 == pay_id_2`).
- Verifies that exactly **one** payment record exists in the database.
- Verifies that the invoice is paid and not double-charged.

### 3.2 `test_two_legitimate_distinct_partial_payments`
- Issues a $50 partial payment with no idempotency key (Invoice total: $150).
- Issues a second $100 partial payment with no idempotency key.
- Verifies that both requests succeed (HTTP 201), receive **different** payment IDs, and transition the invoice to `paid` with total paid balance $150.00.

---

## 4. Concurrency Environment: SQLite vs MySQL 8.4

| Feature | SQLite (In-Memory Test Harness) | MySQL 8.4 (Production Architecture) |
|---|---|---|
| **Constraint Enforcement** | `UNIQUE` constraint on `idempotency_key` column | `UNIQUE KEY uq_payments_idempotency_key (idempotency_key)` |
| **Isolation Mechanics** | Single-writer database-level lock | InnoDB row-level locking + MVCC |
| **IntegrityError Handling** | `sqlite3.IntegrityError` mapped to `sqlalchemy.exc.IntegrityError` | `pymysql.err.IntegrityError` (Error 1062) mapped to `sqlalchemy.exc.IntegrityError` |
| **Rollback Behavior** | Session rollback clears in-memory transaction | Session rollback releases InnoDB gap/row locks |

Both engines enforce uniqueness at the database engine level, ensuring zero duplicate payment records under race conditions.

