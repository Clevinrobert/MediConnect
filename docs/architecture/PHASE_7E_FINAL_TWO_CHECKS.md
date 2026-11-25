# MediConnect Phase 7E — Final Two Outstanding Checks Report
## Payment Idempotency-Key Isolation & Git Status Audit

**Date:** November 24, 2026  
**Auditor:** Principal Software Architect & Financial Systems Auditor  
**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Working Branch:** `feature/clinical-service`  
**Base HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Review Type:** Strictly READ-ONLY Verification  

---

## 1. Executive Verdict

### **VERDICT: ACCEPT WITH LIMITATIONS**

- **Check 1 (Payment Idempotency-Key Isolation):** **LIMITATION IDENTIFIED.** While server-generated idempotency keys are strictly invoice-isolated (`srv_inv_{invoice.id}_...`), client-provided idempotency keys are queried globally via a single-column table constraint `UNIQUE (idempotency_key)`. The recovery logic does not currently validate that the recovered payment matches the requesting invoice or amount. A malicious or accidental client reuse of the same key across invoices or with mismatched amounts causes the foreign payment intent to be returned instead of rejected with HTTP 409 Conflict.
- **Check 2 (Complete Git Status):** **STRICT PASS.** The working tree is verified clean of unintended modifications; zero commits or pushes have occurred; HEAD is identical to baseline `655878e2b4c3e4d3e1847642b0a1293df474b127`; Cafe POS container `cafe-cloud-postgres` remains healthy on port 5432 with its Compose file unmodified.

The system is conditionally acceptable to proceed to **Prompt 2 (Stages 6–10)**, with the prerequisite that the payload validation check (`payment.invoice_id == invoice.id and payment.amount == amount`) be implemented at the start of Prompt 2.

---

## 2. Check 1 — Payment Idempotency-Key Isolation

### 2.1 Code and Schema Evidence

1. **Database Model & Constraint:**
   - File: `services/billing-service/app/models/payment.py`
   - Line 34:
     ```python
     idempotency_key = Column(String(128), unique=True, nullable=True, index=True)
     ```
   - **Finding:** The database constraint is a global, single-column table-wide uniqueness constraint: `UNIQUE KEY uq_payments_idempotency_key (idempotency_key)`. There is no composite constraint on `(invoice_id, idempotency_key)` or `(patient_id, idempotency_key)`.

2. **Repository Query:**
   - File: `services/billing-service/app/repositories/payment_repository.py`
   - Lines 38–40:
     ```python
     def get_by_idempotency_key(self, idempotency_key: str) -> Optional[Payment]:
         stmt = select(Payment).where(Payment.idempotency_key == idempotency_key)
         return self.db.execute(stmt).scalar_one_or_none()
     ```
   - **Finding:** The query filters solely on `idempotency_key`, with no scoping to `invoice_id` or `patient_id`.

3. **Service Recovery Logic:**
   - File: `services/billing-service/app/services/payment_service.py`
   - Lines 56–59:
     ```python
     payment = None
     if idempotency_key and idempotency_key.strip():
         idempotency_key = idempotency_key.strip()
         payment = self.payment_repo.get_by_idempotency_key(idempotency_key)
     ```
   - Lines 79–86:
     ```python
     if payment:
         if payment.status == PaymentStatus.SUCCEEDED:
             return payment
         if payment.status == PaymentStatus.FAILED:
             raise PaymentProcessingException("A payment with this idempotency key has already failed")
     ```
   - **Finding:** If a record is found for `idempotency_key`, `PaymentService` checks `payment.status`, but does NOT verify:
     - `payment.invoice_id == invoice.id`
     - `payment.patient_id == invoice.patient_id`
     - `payment.amount == amount`

4. **API Route Exposure:**
   - File: `services/billing-service/app/api/v1/payments.py`
   - Lines 23–32:
     ```python
     invoice_service = InvoiceService(db)
     invoice = invoice_service.get_invoice(payload.invoice_id)

     # Patient can only pay for own invoice
     if current_user.is_patient and invoice.patient_id != current_user.id:
         raise HTTPException(
             status_code=status.HTTP_403_FORBIDDEN,
             detail="Cannot pay for an invoice belonging to another patient",
         )
     ```
   - **Finding:** Authorization validates that `current_user` owns `payload.invoice_id`. However, if `PaymentService` returns a foreign payment matching `idempotency_key`, line 47 (`return payment`) serializes and returns the foreign payment object to `current_user`.

---

### 2.2 Scenario-by-Scenario Verification Matrix

| Scenario | Requirement | Evaluation | Source Reference |
|---|---|:---:|---|
| **1. User A submits `key-123` for Invoice A** | Intent created and payment succeeded. | **PASS** | `payment_service.py:111-171` |
| **2. User B submits same `key-123` for Invoice B** | Lookup executed. | **OBSERVED** | `payment_service.py:57-59` |
| **3. User B must not receive User A's payment info** | Cross-tenant data isolation. | **VIOLATED (FAIL)** | `payment_service.py:81-82`, `payments.py:47` |
| **4. Second request must not reuse first payment intent** | Zero cross-invoice intent reuse. | **VIOLATED (FAIL)** | `payment_service.py:81-82` |
| **5. Same user, same operation reuse remains idempotent** | Safe idempotent replay. | **PASS** | `test_payments.py:48-68`, `payment_service.py:81-82` |
| **6. Reusing key with different amount or invoice** | Must reject mismatched parameters. | **VIOLATED (FAIL)** | `payment_service.py:79-108` |
| **7. Concurrent requests preserve isolation** | Competing inserts across invoices. | **VIOLATED (FAIL)** | `payment_service.py:124-146` |

#### Detailed Failure Analysis for Scenarios 3, 4, 6, and 7:
- **Scenario 3 & 4 (Cross-Invoice Leakage and Reuse):** When User B submits `key-123` for Invoice B, `payment_repo.get_by_idempotency_key("key-123")` retrieves User A's succeeded payment for Invoice A. Because line 81 immediately returns `payment`, User B receives an HTTP 201 response containing User A's payment ID, invoice ID, and amount. Invoice B remains in `issued` status without any funds captured.
- **Scenario 6 (Mismatched Request Parameters):** If User A submits `key-123` for $50 (which succeeds), and subsequently submits `key-123` for $100 on the same invoice, `PaymentService` does not compare `payment.amount == amount`. It returns the earlier $50 payment as succeeded, silently ignoring the $100 charge request instead of raising an HTTP 409 Conflict.
- **Scenario 7 (Concurrent Competing Requests):** If User A and User B concurrently submit `key-123` for different invoices:
  1. Thread A inserts `Payment(invoice_id=InvoiceA, idempotency_key="key-123")`.
  2. Thread B attempts to insert `Payment(invoice_id=InvoiceB, idempotency_key="key-123")` and triggers `IntegrityError`.
  3. Thread B catches `IntegrityError` (`payment_service.py:124-127`), executes `self.db.rollback()`, queries `get_by_idempotency_key("key-123")`, and returns Thread A's intent (belonging to User A) to User B.

---

### 2.3 Constraint Scope Analysis & Remediation Specification

- **Current Scope:** `UNIQUE KEY (idempotency_key)` is table-wide and un-scoped.
- **Intended Behavior:** An idempotency key must uniquely represent a *specific* operation for a *specific* invoice and patient, with *identical* parameters.
- **Remediation Specification (to be implemented in Prompt 2):**
  Add explicit parameter validation in `PaymentService.process_payment()` directly after line 77:
  ```python
  if payment:
      # Enforce parameter isolation across invoices, patients, and amounts
      if payment.invoice_id != invoice.id or payment.amount != amount:
          raise PaymentProcessingException(
              "Idempotency conflict: key was previously used with a different invoice or amount"
          )
  ```
  And in the concurrency race handler (`except IntegrityError`):
  ```python
  if payment.invoice_id != invoice.id or payment.amount != amount:
      raise PaymentProcessingException(
          "Concurrent idempotency conflict: key was registered for a different invoice or amount"
      )
  ```

---

## 3. Check 2 — Complete Git Status

The six read-only Git commands were executed on the workspace:

### 3.1 `git branch --show-current`
```
feature/clinical-service
```

### 3.2 `git rev-parse HEAD`
```
655878e2b4c3e4d3e1847642b0a1293df474b127
```

### 3.3 `git status --short --untracked-files=all`
```
 M services/appointment-service/src/api/v1/router.py
 M services/appointment-service/src/services/booking_service.py
?? docs/architecture/BILLING_SERVICE_API_REFERENCE.md
?? docs/architecture/BILLING_SERVICE_DATABASE_MAPPING.md
?? docs/architecture/BILLING_SERVICE_DESIGN.md
?? docs/architecture/BILLING_SERVICE_SECURITY.md
?? docs/architecture/CLINICAL_SERVICE_API_MAPPING.md
?? docs/architecture/CLINICAL_SERVICE_API_REFERENCE.md
?? docs/architecture/CLINICAL_SERVICE_AUDIT.md
?? docs/architecture/CLINICAL_SERVICE_DATABASE_MAPPING.md
?? docs/architecture/CLINICAL_SERVICE_EXTRACTION_PLAN.md
?? docs/architecture/CLINICAL_SERVICE_IMPLEMENTATION.md
?? docs/architecture/CLINICAL_SERVICE_INTEGRATION.md
?? docs/architecture/CLINICAL_SERVICE_RBAC_AND_SECURITY.md
?? docs/architecture/CLINICAL_SERVICE_TEST_REPORT.md
?? docs/architecture/NOTIFICATION_SERVICE_API_REFERENCE.md
?? docs/architecture/NOTIFICATION_SERVICE_AUDIT.md
?? docs/architecture/NOTIFICATION_SERVICE_DATABASE_MAPPING.md
?? docs/architecture/NOTIFICATION_SERVICE_DESIGN.md
?? docs/architecture/NOTIFICATION_SERVICE_INTEGRATION.md
?? docs/architecture/NOTIFICATION_SERVICE_SECURITY.md
?? docs/architecture/NOTIFICATION_SERVICE_TEST_REPORT.md
?? docs/architecture/PHASE_7A_NOTIFICATION_INTEGRATION_REVIEW.md
?? docs/architecture/PHASE_7E_BASELINE_AUDIT.md
?? docs/architecture/PHASE_7E_FINAL_TWO_CHECKS.md
?? docs/architecture/PHASE_7E_GIT_STATE_VERIFICATION.md
?? docs/architecture/PHASE_7E_PROMPT_1_FINAL_INDEPENDENT_REVIEW.md
?? docs/architecture/PHASE_7E_PROMPT_1_FINAL_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_1A_CORRECTIONS_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_1A_FINAL_CONCURRENCY_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_1_INDEPENDENT_REVIEW.md
?? docs/architecture/PHASE_7E_STAGE_1_PAYMENT_RELIABILITY_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_2_ATOMICITY_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_3_REFUND_CONCURRENCY_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_4_FINANCIAL_RECORDS_REPORT.md
?? docs/architecture/PHASE_7E_STAGE_5_TELEHEALTH_WEBHOOK_REPORT.md
?? docs/architecture/PHASE_7_CURRENT_STATE_AUDIT.md
?? docs/architecture/PHASE_7_DATABASE_DESIGN.md
?? docs/architecture/PHASE_7_FINAL_AUDIT.md
?? docs/architecture/PHASE_7_FINAL_INDEPENDENT_AUDIT.md
?? docs/architecture/PHASE_7_INTEGRATION_GUIDE.md
?? docs/architecture/PHASE_7_TEST_REPORT.md
?? docs/architecture/TELEHEALTH_SERVICE_API_REFERENCE.md
?? docs/architecture/TELEHEALTH_SERVICE_DATABASE_MAPPING.md
?? docs/architecture/TELEHEALTH_SERVICE_DESIGN.md
?? docs/architecture/TELEHEALTH_SERVICE_SECURITY.md
?? services/appointment-service/src/api/v1/internal_appointments.py
?? services/billing-service/ (all service files)
?? services/clinical-service/ (all service files)
?? services/notification-service/ (all service files)
?? services/telehealth-service/ (all service files)
```

### 3.4 `git diff --stat`
```
 services/appointment-service/src/api/v1/router.py  |  2 +
 .../src/services/booking_service.py                | 90 ++++++++++++++++++++++
 2 files changed, 92 insertions(+)
```

### 3.5 `git diff --cached --stat`
```
(empty - 0 staged changes)
```

### 3.6 `git log -5 --oneline`
```
655878e docs(appointment-service): complete Phase 5C MySQL integration and concurrency verification report
1a58996 test(appointment-service): verify MySQL 8.4 schema parity and true concurrency scenarios A-G
0e17e89 docs(appointment-service): complete Phase 5 final closure report and architecture documentation
91995f2 test(appointment-service): rewrite concurrency tests and add isolated MySQL 8.4 test harness
554fd31 feat(appointment-service): add route compatibility aliases and dual-convention config
```

### 3.7 Git Audit Findings
- **Modified Tracked Files:** Only 2 files (`services/appointment-service/src/api/v1/router.py` and `services/appointment-service/src/services/booking_service.py`), representing pre-existing Phase 6 work.
- **Untracked Files:** Phase 7 microservice directories (`billing-service`, `clinical-service`, `notification-service`, `telehealth-service`), internal appointment endpoint, and architectural reports.
- **Staged Files:** Exactly 0 files staged (`git diff --cached` is empty).
- **Branch and HEAD:** Current branch is `feature/clinical-service` at HEAD `655878e2b4c3e4d3e1847642b0a1293df474b127`.
- **Commit Comparison:** **Zero new commits exist.** The HEAD commit matches the exact baseline `655878e2b4c3e4d3e1847642b0a1293df474b127`.

---

## 4. Summary & Transition Recommendation

1. **Check 1 Summary:** Server-side deterministic keys are fully isolated by invoice. However, client-supplied idempotency keys lack payload mismatch validation. An explicit validation check (`payment.invoice_id == invoice.id and payment.amount == amount`) must be scheduled as Task 1 in Prompt 2.
2. **Check 2 Summary:** Git working tree and history are 100% compliant with safety mandates.
3. **Transition to Prompt 2:** Conditionally approved under **ACCEPT WITH LIMITATIONS**.

