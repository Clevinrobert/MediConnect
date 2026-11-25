# Phase 8 Stage 2 — Service Database Ownership Matrix & Boundary Analysis

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Microservices Architect & Database Engineer  

---

## 1. Executive Summary

A foundational tenet of microservices architecture is the **Single Writer Principle**: each database table must be strictly owned by exactly one microservice. Direct cross-service write operations bypass domain validation, introduce concurrency race conditions, and prevent independent database scaling.

This document establishes the authoritative ownership boundaries for all **38 MediConnect tables**, maps data access patterns (read vs. write), catalogues direct database access violations in the transitional architecture, and defines the target database boundaries.

---

## 2. Authoritative Service Ownership Summary

```
+--------------------------------------------------------------------------------------------------------+
|                                  MEDICONNECT MICROSERVICES DOMAINS                                     |
+-----------------------------------+----------------------------------+---------------------------------+
| Identity Service (8001)           | Patient & Provider (8002)        | Appointment Service (8003)      |
| • roles                           | • departments                    | • appointments                  |
| • users                           | • specialities                   | • doctor_schedules              |
| • user_roles                      | • doctor_specialities            | • doctor_breaks                 |
|                                   | • patient_profiles               | • doctor_holidays               |
|                                   | • doctor_profiles                | • doctor_unavailable_periods    |
|                                   | • receptionist_profiles          |                                 |
|                                   | • admin_profiles                 |                                 |
+-----------------------------------+----------------------------------+---------------------------------+
| Clinical Service (8004)           | Notification Service (8005)      | Telehealth Service (8006)       |
| • consultations                   | • notifications                  | • telehealth_sessions           |
| • consultation_amendments         | • notification_preferences       | • session_participants          |
| • prescriptions                   | • notification_templates         | • session_events                |
| • prescription_items              | • notification_delivery_attempts | • telehealth_webhook_events     |
| • prescription_documents          | • consumed_events                | • outbox_events (telehealth)    |
| • clinical_audit_logs             |                                  |                                 |
+-----------------------------------+----------------------------------+---------------------------------+
| Billing Service (8007)                                                                                 |
| • invoices, invoice_items, payments, refunds, transactions, billing_webhook_events, outbox_events       |
+--------------------------------------------------------------------------------------------------------+
```

---

## 3. Detailed Service Ownership & Dependency Profiles

### 3.1 Identity Service (Port 8001)
- **Database Target:** `mediconnect_identity`
- **Tables Owned (Exclusive Writer):** `roles`, `users`, `user_roles` (3 tables).
- **Direct Reads:** `roles`, `users`, `user_roles`.
- **Direct Writes:** `roles`, `users`, `user_roles`.
- **Invariants Enforced:**
  - Password hashing (Argon2 / bcrypt) and salt generation.
  - JWT creation and public/private key cryptographic verification.
  - Unique email address constraint across active user accounts.
  - RBAC role assignment invariants.
- **External Dependencies:** None (Root authority for authentication).
- **Inbound Consumers:** All 6 peer services rely on Identity JWT tokens for authentication.

### 3.2 Patient & Provider Service (Port 8002)
- **Database Target:** `mediconnect_patient_provider`
- **Tables Owned (Exclusive Writer):** `departments`, `specialities`, `doctor_specialities`, `patient_profiles`, `doctor_profiles`, `receptionist_profiles`, `admin_profiles` (7 tables).
- **Direct Reads:** Own tables + logical read of `users.id`.
- **Direct Writes:** Own tables only.
- **Invariants Enforced:**
  - Unique doctor license numbers (`license_number`).
  - Active departmental assignment for medical practitioners.
  - 1-to-1 relationship between `user_id` and profile entities.
- **API Dependencies:** Identity Service (User existence validation).
- **Inbound Consumers:** Appointment, Clinical, Telehealth, and Billing services validate doctor/patient IDs against this service.

### 3.3 Appointment Service (Port 8003)
- **Database Target:** `mediconnect_appointment`
- **Tables Owned (Exclusive Writer):** `appointments`, `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods` (5 tables).
- **Direct Reads:** Own tables. In transitional architecture: directly queries `doctor_profiles` and `patient_profiles`.
- **Direct Writes:** Own tables only.
- **Invariants Enforced:**
  - **No Double Booking:** Enforces exclusive row locking on doctor slot intervals.
  - Overlap prevention across recurring breaks, calendar holidays, and unavailable periods.
  - Monotonic appointment status transitions (`CONFIRMED` $\to$ `CANCELLED` / `COMPLETED`).
- **API Dependencies:**
  - Patient & Provider Service: Validate doctor availability and patient active status.
- **Inbound Consumers:** Clinical (consultation encounters), Telehealth (video session creation), and Billing (consultation invoicing).

### 3.4 Clinical Service (Port 8004)
- **Database Target:** `mediconnect_clinical`
- **Tables Owned (Exclusive Writer):** `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs` (6 tables).
- **Direct Reads:** Own tables. In transitional architecture: directly reads `appointments` via read-only `external.py`.
- **Direct Writes:** Own tables only.
- **Invariants Enforced:**
  - **Append-Only Clinical Notes:** Existing consultations cannot be modified in-place; amendments are recorded via `consultation_amendments`.
  - **Tamper-Evident Prescriptions:** SHA-256 document hashing recorded in `prescription_documents`.
  - Immutable HIPAA/GDPR clinical record access logs in `clinical_audit_logs`.
- **API Dependencies:**
  - Appointment Service: Calls `GET /api/v1/internal/appointments/{id}` to verify appointment state before creating consultations.
- **Inbound Consumers:** Patient and Doctor portals for electronic health records (EHR).

### 3.5 Notification Service (Port 8005)
- **Database Target:** `mediconnect_notification`
- **Tables Owned (Exclusive Writer):** `notifications`, `notification_preferences`, `notification_templates`, `notification_delivery_attempts`, `consumed_events` (5 tables).
- **Direct Reads:** Own tables. Reads user recipient info.
- **Direct Writes:** Own tables only.
- **Invariants Enforced:**
  - Consumer deduplication via `consumed_events (event_uuid)`.
  - Strict patient privacy: zero diagnostic/clinical details stored in notification message bodies.
  - Exponential backoff with jitter on third-party provider failures (SendGrid, Twilio).
- **API Dependencies:** None (Driven by asynchronous HTTP outbox events or message broker).
- **Inbound Consumers:** All domain services dispatching user notifications.

### 3.6 Telehealth Service (Port 8006)
- **Database Target:** `mediconnect_telehealth`
- **Tables Owned (Exclusive Writer):** `telehealth_sessions`, `session_participants`, `session_events`, `telehealth_webhook_events`, `outbox_events` (5 tables).
- **Direct Reads:** Own tables.
- **Direct Writes:** Own tables only.
- **Invariants Enforced:**
  - 1-to-1 mapping between appointment and active video session (`UNIQUE(appointment_id)`).
  - External webhook signature verification and deduplication (`telehealth_webhook_events`).
  - Zero video/audio recording storage within database.
- **API Dependencies:** Appointment Service (validates appointment time and participants).
- **Event Outbox:** Dispatches `telehealth.session.started` and `telehealth.session.completed`.

### 3.7 Billing Service (Port 8007)
- **Database Target:** `mediconnect_billing`
- **Tables Owned (Exclusive Writer):** `invoices`, `invoice_items`, `payments`, `refunds`, `transactions`, `billing_webhook_events`, `outbox_events` (7 tables).
- **Direct Reads:** Own tables.
- **Direct Writes:** Own tables only.
- **Invariants Enforced:**
  - Payment intent pre-registration before payment provider invocation.
  - Idempotent payment recovery on client retries.
  - Balance invariant: $\sum \text{Refunds} \le \text{Payment.amount}$ enforced via `SELECT ... FOR UPDATE`.
  - Single-entry immutable financial ledger in `transactions`.
- **API Dependencies:** Appointment Service (validates billable appointment).
- **Event Outbox:** Dispatches `billing.payment.succeeded`, `billing.payment.failed`, and `billing.refund.completed`.

---

## 4. Audit of Direct Cross-Service Database Access Violations

In the current transitional architecture, several services bypass service APIs by reading tables owned by peer services via shared database connections:

| Violating Service | Table Accessed | Authoritative Owner | Violation Type | Transitional Mitigation | Target Architecture Remedy |
|---|---|---|---|---|---|
| **Appointment (8003)** | `users` | Identity (8001) | Direct SQL Read | Read-only ORM model in `models.py` | Call Identity Service API or decode JWT claims |
| **Appointment (8003)** | `doctor_profiles` | Patient & Provider (8002) | Direct SQL Read / FK | Physical FK in `models.py` | Call Patient & Provider API (`/api/v1/doctors/{id}`) |
| **Appointment (8003)** | `patient_profiles` | Patient & Provider (8002) | Direct SQL Read / FK | Physical FK in `models.py` | Call Patient & Provider API (`/api/v1/patients/{id}`) |
| **Clinical (8004)** | `appointments` | Appointment (8003) | Direct SQL Read | Read-only model in `external.py` | Replaced by `appointment_client.py` API call; remove `external.py` |
| **Clinical (8004)** | `doctor_profiles` | Patient & Provider (8002) | Direct SQL Read | Read-only model in `external.py` | Query P&P Service API |
| **Clinical (8004)** | `patient_profiles` | Patient & Provider (8002) | Direct SQL Read | Read-only model in `external.py` | Query P&P Service API |
| **Billing (8007)** | `users` | Identity (8001) | Direct SQL Read | Read-only model in `external.py` | Decode JWT token claims; remove table read |
| **Billing (8007)** | `appointments` | Appointment (8003) | Direct SQL Read | Read-only model in `external.py` | Call Appointment internal verification endpoint |
| **Telehealth (8006)**| `appointments` | Appointment (8003) | Direct SQL Read | Read-only model in `external.py` | Call Appointment internal verification endpoint |
| **Notification (8005)**| `users` | Identity (8001) | Direct SQL Read | Read-only model in `external.py` | User contact info provided in event payload |

---

## 5. Architectural Principles for Cross-Service Decoupling

To achieve complete database-per-service isolation without data corruption:
1. **Zero Cross-Database Foreign Keys:** Foreign keys cannot cross database schema boundaries.
2. **Logical IDs with Synchronous Pre-Validation:** Inbound requests validate external IDs via lightweight HTTP endpoints with local caching (e.g., verifying `appointment_id` or `patient_id` exists before issuing invoice).
3. **Event Payload Self-Sufficiency:** Domain events (e.g., `appointment.booked`) must include necessary denormalized context (patient name, email, start time) so consumers (Notification Service) do not need to query the producer's database.
4. **No 2-Phase Commit (2PC):** Distributed transactions across microservices introduce operational brittleness and blocking latency. Consistency is maintained via the **Transactional Outbox Pattern** and idempotent consumer handlers.

