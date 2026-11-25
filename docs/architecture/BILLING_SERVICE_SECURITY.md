# Billing Service Security Architecture

**Service:** Billing Service  
**Port:** 8007  
**Security Scope:** Authentication, Authorization, Decimal Precision, Cardholder Data Protection (PCI-DSS Scoping), Webhook Integrity.

---

## 1. Authentication & JWT Token Verification

- The service validates incoming bearer tokens using a shared HMAC-SHA256 implementation adhering to Identity Service standards.
- Token validation inspects:
  - Signature integrity against `JWT_SECRET_KEY`
  - Token expiration timestamp (`exp`) with clock skew tolerance
  - User identity (`sub` / `user_id`) and assigned permissions (`role`)

---

## 2. Multi-Tenant Role-Based Access Control (RBAC)

1. **Patient Data Isolation:**
   - Patients can only query invoices and payments linked to their verified `patient_id`.
   - Any attempt by a patient to view or pay another user's invoice yields `403 Forbidden`.
2. **Clinical and Staff Roles:**
   - Doctors, nurses, and receptionists can issue invoices for appointments and query balances.
3. **Admin Exclusivity for Refunds:**
   - Refund initiation (`POST /api/v1/refunds/`) is strictly restricted to users holding the `admin` role. Doctors, patients, and unauthorized staff receive `403 Forbidden`.

---

## 3. Financial Invariants & Concurrency Protection

1. **Idempotency Safeguard:**
   - All payment endpoints accept an optional `idempotency_key`. The service tracks unique keys to guarantee that network retries or double-clicks never trigger duplicate financial charges.
2. **Decimal Precision & Zero Float Rounding:**
   - All arithmetic utilizes Python's `Decimal` module and database `NUMERIC(10, 2)`. This eliminates binary floating-point representation bugs in currencies.
3. **Immutable Ledger:**
   - The `transactions` table records all adjustments. Rows are append-only.

---

## 4. PCI-DSS Scoping & Sensitive Data Redaction

1. **No PAN or CVV Storage:**
   - Primary Account Numbers (PAN) and CVV codes are never stored in any database column.
   - Payments rely on gateway tokens (`payment_token`) or external gateway session IDs.
2. **Automated Logging Redaction:**
   - Custom log formatter `FinancialMaskingFormatter` scans log messages for credit card patterns and CVV sequences, automatically masking all digits except the last four (e.g. `************4242`).

---

## 5. Webhook Signature Verification

- Payment gateway callbacks to `/api/v1/webhooks/payment` require the `X-Webhook-Signature` header.
- The service executes constant-time HMAC-SHA256 signature comparison (`hmac.compare_digest`) using `PAYMENT_WEBHOOK_SECRET`.
- Calls with mismatched or absent signatures are rejected with `401 Unauthorized`.

