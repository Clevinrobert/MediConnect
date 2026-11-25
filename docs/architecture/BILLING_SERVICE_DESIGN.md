# Billing Service Architecture Design

**Service:** Billing Service  
**Port:** 8007  
**Framework:** FastAPI / SQLAlchemy 2.0  
**Domain Boundary:** Invoices, Payment Charges, Refunds, Ledger Accounting, and Gateway Integrations.

---

## 1. Domain Boundary & Core Philosophy

The Billing Service owns the financial and invoicing domain within MediConnect. Its core responsibilities include:
1. **Invoice Lifecycle Management:** Generating detailed, line-itemed invoices for appointments, clinical procedures, and telehealth sessions. Tracking invoice states (`draft`, `issued`, `partially_paid`, `paid`, `void`, `overdue`).
2. **Strict Decimal Precision:** Zero floating-point arithmetic. Every currency transaction uses Python's `Decimal` type and database `NUMERIC(10, 2)` to eliminate rounding errors in medical billing and tax calculations.
3. **Single-Entry Audit Transaction History:** Every money movement (charges, refunds, adjustments) writes an immutable record to the `transactions` table linked to both the payment and the invoice, providing an append-only audit trail.
4. **Payment Gateway Abstraction:** Encapsulated provider interface (`BasePaymentProvider`) decoupling billing business logic from specific vendors (Stripe, Square, PayPal, Authorize.Net). Includes deterministic `MockPaymentProvider` for continuous integration.
5. **Privacy & Clinical Separation:** **Zero Clinical Notes or Diagnosis Storage.** The Billing Service receives only item descriptions (e.g., "Consultation 30 min", "Follow-up Visit") and amounts. It never accesses or stores patient medical records, prescription details, or doctor consultation notes.

---

## 2. Service Interactions & Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Patient
    actor Doctor
    participant Appt as Appointment Service (8003)
    participant Bill as Billing Service (8007)
    participant Gate as Payment Gateway (Mock/Stripe)
    participant Notif as Notification Service (8005)

    Note over Doctor,Bill: 1. Invoice Generation
    Doctor->>Bill: POST /api/v1/invoices (patient_id, appointment_id, items)
    Bill->>Appt: GET /api/v1/internal/appointments/{id} (Validate)
    Appt-->>Bill: Appointment Details (Verified)
    Bill->>Bill: Compute Decimal Totals (Subtotal, Tax, Total)
    Bill->>Bill: Persist Invoice & InvoiceItems (Status: ISSUED)
    Bill->>Notif: POST /api/v1/notifications (Invoice Issued Notice)

    Note over Patient,Bill: 2. Payment Processing
    Patient->>Bill: POST /api/v1/payments (invoice_id, amount, idempotency_key)
    Bill->>Bill: Check Idempotency (Prevent double-charge)
    Bill->>Gate: process_payment(amount, currency, method)
    Gate-->>Bill: PaymentResult(success=True, txn_id)
    Bill->>Bill: Record Payment (SUCCEEDED)
    Bill->>Bill: Record Transaction Ledger (CHARGE)
    Bill->>Bill: Update Invoice Status (PAID)
    Bill->>Notif: POST /api/v1/notifications (Payment Receipt)
    Bill-->>Patient: Payment Confirmation

    Note over Bill,Gate: 3. Refund Processing (Admin Only)
    actor Admin
    Admin->>Bill: POST /api/v1/refunds (payment_id, amount, reason)
    Bill->>Gate: process_refund(txn_id, amount)
    Gate-->>Bill: RefundResult(success=True, ref_id)
    Bill->>Bill: Record Refund (SUCCEEDED)
    Bill->>Bill: Record Transaction Ledger (REFUND)
    Bill->>Bill: Update Payment Status (REFUNDED)
    Bill-->>Admin: Refund Confirmation
```

---

## 3. Financial Invariants

1. **Precision Rule:** Every column representing money is typed as `NUMERIC(10, 2)`. Float casting is forbidden across all models, schemas, and services.
2. **Mathematical Balance:** `subtotal + tax_amount - discount_amount == total_amount` is enforced upon invoice creation.
3. **Audit Ledger:** Payments and refunds are permanently immutable. Any modification to a balance creates an offsetting transaction record in `transactions`.
4. **Idempotency Protection:** Payment calls support unique `idempotency_key` strings. Retried requests return the original payment record without re-charging the customer card or gateway.

