# Phase 7E Stage 2 — Billing Atomicity & Transaction Boundary Report

## 1. Executive Summary

Phase 7E Stage 2 resolved the multi-commit atomicity flaw in the Billing Service. Previously, payment finalization and refund operations executed multiple separate `session.commit()` calls across different repository methods. A failure occurring mid-way (e.g. during transaction ledger insertion or invoice status transition) left the database in a partially updated, inconsistent state where money was recorded as captured or refunded without matching audit ledger entries or invoice status updates.

Under Stage 2, strict single-transaction boundaries were implemented for both `PaymentService` and `RefundService`. All entity modifications are flushed within an ambient transaction block, and committed atomically at the very end. If any step fails, the entire transaction is rolled back.

---

## 2. Architecture & Design

### 2.1 Repository Ambient Transaction Support
All billing repositories (`PaymentRepository`, `InvoiceRepository`, `TransactionRepository`, `RefundRepository`) were refactored with an optional `commit: bool = True` argument:
- Default `commit=True` preserves standalone repository backward compatibility.
- `commit=False` performs `db.flush()` instead of `db.commit()`, keeping all changes uncommitted within the active session transaction.

### 2.2 Payment Finalization Transaction Boundary
File: `services/billing-service/app/services/payment_service.py` (`_finalize_successful_payment`)

The finalization workflow:
1. Updates `Payment` status to `SUCCEEDED`, records provider transaction ID, and sets `completed_at`.
2. Creates `Transaction` audit ledger entry (`transaction_type="charge"`, status `"succeeded"`).
3. Computes updated total paid balance on invoice and updates `Invoice` status (`paid` or `partially_paid`).
4. Executes `self.db.commit()`.
5. On **any** exception (e.g., integrity conflict, flush error, connection failure), `self.db.rollback()` is executed, restoring the session and preventing orphan records.
6. Non-blocking Notification Service dispatch is called **only after** successful transaction commit.

```python
try:
    payment.status = PaymentStatus.SUCCEEDED
    payment.provider_transaction_id = result.transaction_id
    payment.completed_at = now
    self.db.add(payment)

    existing_txns = self.transaction_repo.get_by_payment(payment.id)
    if not existing_txns:
        transaction = Transaction(...)
        self.transaction_repo.create(transaction, commit=False)

    # Re-calculate total paid from all succeeded payments on this invoice
    total_paid = sum(...)
    if total_paid >= invoice.total_amount:
        self.invoice_repo.update_status(invoice, "paid", paid_at=now, commit=False)
    elif total_paid > Decimal("0.00"):
        self.invoice_repo.update_status(invoice, "partially_paid", commit=False)

    self.db.commit()
    self.db.refresh(payment)
except Exception as exc:
    self.db.rollback()
    logger.error(f"Atomic commit failed during payment finalization: {exc}")
    raise PaymentProcessingException("Transaction finalization failed. Database rolled back cleanly.")
```

### 2.3 Refund Finalization Transaction Boundary
File: `services/billing-service/app/services/refund_service.py` (`process_refund`)

The refund workflow:
1. Obtains row lock on payment via `payment_repo.get_by_id_for_update(payment_id)`.
2. Validates refund amount against remaining refundable balance under row lock.
3. Invokes provider refund API (`provider.process_refund`).
4. Begins atomic database update block:
   - Creates `Refund` record with provider refund ID (`commit=False`).
   - Creates `Transaction` audit ledger entry (`transaction_type="refund"`, `commit=False`).
   - Updates `Payment` status (`refunded` or `partially_refunded`, `commit=False`).
   - Updates `Invoice` status (`refunded` or `partially_paid`, `commit=False`).
   - Executes `self.db.commit()`.
5. On any exception, `self.db.rollback()` is executed, ensuring zero orphan records.
6. Notification Service dispatch occurs **only after** successful commit.

---

## 3. Failure Injection & Resilience Verification

Test Suite: `services/billing-service/tests/test_atomicity.py`

### 3.1 Test Case: Transaction Ledger Creation Failure
- **Test:** `test_payment_atomicity_transaction_record_failure_rolls_back_payment_and_invoice`
- **Injection:** Monkeypatches `TransactionRepository.create` to raise `RuntimeError("Simulated ledger write failure")`.
- **Assertion:**
  - `PaymentProcessingException` is raised.
  - `payment.status` is NOT `succeeded` (remains `processing` or rolled back).
  - No `Transaction` ledger records exist in the database.
  - `invoice.status` is NOT `paid` (remains `issued`).

### 3.2 Test Case: Database Commit Failure
- **Test:** `test_payment_atomicity_commit_failure_rolls_back_all`
- **Injection:** Monkeypatches `db_session.commit` to raise `SQLAlchemyError("Simulated commit disk failure")`.
- **Assertion:**
  - `PaymentProcessingException` is raised.
  - All writes rolled back via `db_session.rollback()`.
  - Database contains zero successful payments or transactions for the invoice.

### 3.3 Test Case: Refund Failure Rollback
- **Test:** `test_refund_atomicity_failure_rolls_back_all`
- **Injection:** Monkeypatches `TransactionRepository.create` during refund to raise `RuntimeError("DB ledger failure during refund")`.
- **Assertion:**
  - `PaymentProcessingException` is raised.
  - No `Refund` record is persisted.
  - No refund `Transaction` record is persisted.
  - `Payment` status remains `succeeded` (not marked refunded).
  - `Invoice` status remains `paid`.

### 3.4 Test Case: Retry After Rollback
- **Test:** `test_retry_after_atomicity_rollback`
- **Verification:**
  - First attempt fails due to simulated ledger crash.
  - Second attempt with the same idempotency key succeeds cleanly.
  - Final database state contains exactly 1 payment, 1 transaction ledger entry, and invoice marked `paid`.

All 4 atomicity tests pass cleanly.

