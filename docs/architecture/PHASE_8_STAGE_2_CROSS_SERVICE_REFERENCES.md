# Phase 8 Stage 2 — Cross-Service Foreign Key Decoupling & Logical Reference Design

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Microservices Architect & Database Migration Engineer  

---

## 1. Executive Summary & Finding F-05 Analysis

In the transitional shared database architecture inherited from the Django monolith, physical relational foreign key constraints (`REFERENCES`) exist across tables owned by different microservices.

During the Phase 8 Stage 1 audit (Finding F-05), the test database `mediconnect_appointment_test` co-located `doctor_profiles` and `patient_profiles` with `appointments`, asserting physical foreign key `RESTRICT` behavior (MySQL error `1451`). While valid for a shared single-schema monolithic database, **physical foreign keys cannot span independent microservice databases**.

This document maps all cross-service physical relationships, analyzes migration requirements, designs their replacement with **logical identifiers**, and details the application-level validation mechanisms to guarantee referential integrity without distributed transactions.

---

## 2. Complete Inventory of Cross-Service Physical References

```
[Identity Service: users]
       ▲           ▲               ▲                     ▲
       │ user_id   │ user_id       │ user_id             │ recipient_id
[Patient & Prov] [Clinical]   [Consult. Amend.]     [Notifications]
       ▲
       │ doctor_id / patient_id
[Appointment: appointments] <─────── [Clinical: consultations]
                                             ▲
                                             │ consultation_id
                                     [Prescriptions]
```

### Detailed Cross-Boundary Reference Catalog

| Source Table | Source Service | Column | Target Table | Target Service | Existing Physical Constraint | Target Logical Reference | Validation Mechanism |
|---|---|---|---|---|---|---|---|
| `patient_profiles` | Patient & Provider | `user_id` | `users` | Identity | `FK (RESTRICT)` | Logical `user_id (BIGINT)` | Synchronous API: `GET /api/v1/users/{id}` on profile creation |
| `doctor_profiles` | Patient & Provider | `user_id` | `users` | Identity | `FK (RESTRICT)` | Logical `user_id (BIGINT)` | Synchronous API: `GET /api/v1/users/{id}` on doctor creation |
| `receptionist_profiles` | Patient & Provider | `user_id` | `users` | Identity | `FK (RESTRICT)` | Logical `user_id (BIGINT)` | Synchronous API: `GET /api/v1/users/{id}` on creation |
| `admin_profiles` | Patient & Provider | `user_id` | `users` | Identity | `FK (RESTRICT)` | Logical `user_id (BIGINT)` | Synchronous API: `GET /api/v1/users/{id}` on creation |
| `doctor_schedules` | Appointment | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (CASCADE/RESTRICT)` | Logical `doctor_id (BIGINT)` | Pre-validated on doctor onboarding via P&P event |
| `doctor_breaks` | Appointment | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (CASCADE/RESTRICT)` | Logical `doctor_id (BIGINT)` | Pre-validated on schedule creation |
| `doctor_holidays` | Appointment | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (CASCADE/RESTRICT)` | Logical `doctor_id (BIGINT)` | Pre-validated on holiday creation |
| `doctor_unavailable_periods`| Appointment | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (CASCADE/RESTRICT)` | Logical `doctor_id (BIGINT)` | Pre-validated on unavail period creation |
| `appointments` | Appointment | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (RESTRICT)` | Logical `doctor_id (BIGINT)` | Pre-flight validation via `GET /api/v1/doctors/{id}` |
| `appointments` | Appointment | `patient_id` | `patient_profiles` | Patient & Provider | `FK (RESTRICT)` | Logical `patient_id (BIGINT)` | Pre-flight validation via `GET /api/v1/patients/{id}` |
| `consultations` | Clinical | `appointment_id` | `appointments` | Appointment | `FK (RESTRICT)` | Logical `appointment_id (BIGINT)` | Internal API: `GET /api/v1/internal/appointments/{id}` |
| `consultations` | Clinical | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (RESTRICT)` | Logical `doctor_id (BIGINT)` | Inherited from validated appointment |
| `consultations` | Clinical | `patient_id` | `patient_profiles` | Patient & Provider | `FK (RESTRICT)` | Logical `patient_id (BIGINT)` | Inherited from validated appointment |
| `consultation_amendments` | Clinical | `amended_by_id` | `users` | Identity | `FK (RESTRICT)` | Logical `user_id (BIGINT)` | Verified from authenticated JWT token claims |
| `prescriptions` | Clinical | `doctor_id` | `doctor_profiles` | Patient & Provider | `FK (RESTRICT)` | Logical `doctor_id (BIGINT)` | Verified from consultation author identity |
| `prescriptions` | Clinical | `patient_id` | `patient_profiles` | Patient & Provider | `FK (RESTRICT)` | Logical `patient_id (BIGINT)` | Verified from consultation record |
| `clinical_audit_logs` | Clinical | `user_id` | `users` | Identity | `FK (RESTRICT)` | Logical `user_id (BIGINT)` | Verified from authenticated JWT token claims |
| `notifications` | Notification | `recipient_id` | `users` | Identity | `FK (CASCADE/SET NULL)` | Logical `user_id (BIGINT)` | Provided directly in event dispatch payload |

---

## 3. Mandatory Migration Rules & Safeguards

1. **Zero Premature Foreign Key Dropping:** Existing physical foreign keys on the shared MySQL schema must **NOT** be dropped until all dependent services have transitioned to API/event validation and independent databases are provisioned.
2. **Prohibition of Distributed 2-Phase Commit (2PC):** XA / distributed transactions across microservices create tight coupling, latency amplification, and single points of failure. MediConnect strictly prohibits distributed database transactions.
3. **Internal-Only Verification Endpoints:** Services expose dedicated high-performance internal verification endpoints:
   - Appointment Service: `GET /api/v1/internal/appointments/{id}` (already implemented in Stage 1).
   - Patient & Provider Service: `GET /api/v1/internal/doctors/{id}/verify` and `GET /api/v1/internal/patients/{id}/verify`.
4. **Resilient Local Caching:** Read-heavy validation lookups (e.g., verifying whether a doctor license is active) utilize local in-memory TTL caches (e.g., Cachetools / Redis with a 60-second TTL), insulating booking operations from transient network latency.

---

## 4. Application-Level Referential Integrity Lifecycle

### 4.1 Appointment Creation Flow (Decoupled)
```mermaid
sequenceDiagram
    autonumber
    actor Patient
    participant ApptService as Appointment Service (8003)
    participant PPService as Patient & Provider (8002)
    participant MySQLAppt as MySQL: mediconnect_appointment

    Patient->>ApptService: POST /api/v1/appointments/ (doctor_id=1, patient_id=10, slot)
    ApptService->>PPService: GET /api/v1/internal/doctors/1/status
    PPService-->>ApptService: HTTP 200 { "active": true, "department_id": 1 }
    ApptService->>MySQLAppt: SELECT ... FOR UPDATE (Check slot concurrency)
    Note over MySQLAppt: Exclusive InnoDB row lock acquired
    ApptService->>MySQLAppt: INSERT INTO appointments (doctor_id=1, patient_id=10, status='CONFIRMED')
    MySQLAppt-->>ApptService: Commit successful
    ApptService-->>Patient: HTTP 201 Created { appointment_id: 501 }
```

### 4.2 Handling Entity Deletions (Replacing `ON DELETE RESTRICT`)
Under monolithic MySQL, if a doctor profile had active appointments, `DELETE FROM doctor_profiles WHERE id = 1` was blocked with error `1451: Cannot delete or update a parent row: a foreign key constraint fails`.

In a decoupled architecture:
1. **Physical Deletions Replaced with Soft Deactivations:** Doctor and patient profiles must never be physically deleted (`DELETE FROM`). Instead, Patient & Provider Service sets `is_active = FALSE` and `deactivated_at = NOW()`.
2. **Deactivation Check:** When deactivating a doctor, Patient & Provider Service calls Appointment Service:
   `GET /api/v1/internal/appointments?doctor_id=1&status=CONFIRMED&future=true`
   If active future appointments exist, the deactivation request is rejected:
   `HTTP 409 Conflict: Cannot deactivate doctor with active future appointments. Reassign or cancel appointments first.`

---

## 5. Transitional Compatibility Strategy

During the transitional phase where some services access the shared database:
1. **Intra-Service References Retain Physical Constraints:**
   Foreign keys that exist *within* a single service's boundary remain physical:
   - `invoice_items.invoice_id -> invoices.id` (CASCADE)
   - `refunds.payment_id -> payments.id` (CASCADE)
   - `transactions.payment_id -> payments.id` (SET NULL)
   - `prescription_items.prescription_id -> prescriptions.id` (CASCADE)
   - `session_participants.session_id -> telehealth_sessions.id` (CASCADE)
2. **Cross-Service References Transition to Non-Enforced Indexes:**
   When tables are split into separate service schemas, cross-service foreign keys are replaced with standard non-unique `B-Tree` indexes on the foreign ID columns:
   ```sql
   -- On mediconnect_appointment.appointments:
   ALTER TABLE appointments DROP FOREIGN KEY fk_appointments_doctor;
   ALTER TABLE appointments DROP FOREIGN KEY fk_appointments_patient;
   ALTER TABLE appointments ADD INDEX idx_appointments_doctor_id (doctor_id);
   ALTER TABLE appointments ADD INDEX idx_appointments_patient_id (patient_id);
   ```
   This maintains query performance for join-less microservice lookups while severing the physical database dependency.

