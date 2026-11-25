# Phase 8 Stage 2 — Phased Database Migration Roadmap (Waves 0–6)

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Migration Engineer & Database Reliability Architect  

---

## 1. Executive Summary & Migration Principles

Migrating MediConnect from a monolithic shared database with physical foreign keys to an independent Database-per-Service architecture carries operational, financial, and clinical data risks. 

To eliminate downtime, prevent data loss, and maintain backward compatibility throughout the transition, this roadmap specifies a **7-stage phased migration sequence (Waves 0 through 6)**. Every wave operates under strict non-destructive principles:
1. **Expand-and-Contract (Parallel Run):** Schemas and APIs are expanded to support both legacy and new patterns before obsolete structures are contracted.
2. **Deterministic Rollback Runbooks:** Every wave defines automated validation queries, explicit rollback triggers, and fast-rollback procedures.
3. **Data Immutability:** Financial transaction ledgers and clinical audit logs are never modified in-place.

---

## 2. High-Level Migration Wave Sequence

```
+-------------------------------------------------------------------------------------------------------+
| Wave 0: Preparation, Rehearsal, Baseline Backups & Data Integrity Audit                               |
+-------------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+-------------------------------------------------------------------------------------------------------+
| Wave 1: Independent Core Databases (Identity & Patient/Provider)                                      |
| • Extract mediconnect_identity (roles, users, user_roles)                                             |
| • Extract mediconnect_patient_provider (departments, profiles)                                        |
+-------------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+-------------------------------------------------------------------------------------------------------+
| Wave 2: Appointment & Scheduling Database Isolation                                                   |
| • Extract mediconnect_appointment (schedules, breaks, holidays, appointments)                        |
| • Implement physical Transactional Outbox for appointment events                                      |
+-------------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+-------------------------------------------------------------------------------------------------------+
| Wave 3: Clinical & Medical Records Database Isolation                                                 |
| • Extract mediconnect_clinical (consultations, prescriptions, documents, audit logs)                  |
| • Retain internal consultation-prescription cascade                                                  |
+-------------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+-------------------------------------------------------------------------------------------------------+
| Wave 4: Supporting Services (Notification & Telehealth Isolation)                                     |
| • Finalize mediconnect_notification (consumed_events deduplication)                                   |
| • Finalize mediconnect_telehealth (sessions, participants, outbox_events)                             |
+-------------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+-------------------------------------------------------------------------------------------------------+
| Wave 5: Financial Hardening (Billing Database & Idempotency Migration)                                 |
| • Finalize mediconnect_billing (invoices, payments, refunds, transactions, outbox)                    |
| • Online DDL: Transition to tenant-scoped UNIQUE(patient_id, idempotency_key)                         |
| • Formalize Invoice voiding on clinical appointment cancellation                                      |
+-------------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+-------------------------------------------------------------------------------------------------------+
| Wave 6: Monolith Decoupling & Legacy Cleanup                                                          |
| • Drop cross-service physical foreign keys on shared database                                          |
| • Decommission legacy Django ORM direct database access paths                                         |
+-------------------------------------------------------------------------------------------------------+
```

---

## 3. Wave-by-Wave Execution Specifications

### Wave 0 — Preparation, Baseline Backups & Data Hygiene
- **Preconditions:** All microservices healthy; Cafe POS confirmed untouched on port 5432; host port 3306 protected.
- **Actions:**
  1. Full binary log and physical snapshot backup of all databases.
  2. Data integrity verification query across the 38 tables (checking for orphan foreign keys, negative balances, and invalid dates).
  3. Deploy test harness rehearsal on isolated MySQL instance `127.0.0.1:3307`.
- **Validation Query:**
  ```sql
  -- Verify zero orphan records across appointments
  SELECT COUNT(*) FROM appointments a 
  LEFT JOIN doctor_profiles d ON a.doctor_id = d.id 
  WHERE d.id IS NULL;
  ```
- **Rollback Procedure:** N/A (Zero-state read-only verification).

---

### Wave 1 — Identity and Patient & Provider Extraction
- **Preconditions:** Wave 0 complete.
- **Target Databases:** `mediconnect_identity`, `mediconnect_patient_provider`.
- **Schema & Data Migration:**
  1. Provision `mediconnect_identity`; replicate `roles`, `users`, `user_roles`.
  2. Provision `mediconnect_patient_provider`; replicate `departments`, `specialities`, `doctor_specialities`, `patient_profiles`, `doctor_profiles`, `receptionist_profiles`, `admin_profiles`.
  3. Deploy Dual-Write / Replication to keep tables synchronized with monolith during rollout.
  4. Point Identity Service (8001) and Patient & Provider Service (8002) connection strings to their dedicated databases.
- **Validation:**
  ```sql
  SELECT (SELECT COUNT(*) FROM mediconnect_identity.users) AS identity_users,
         (SELECT COUNT(*) FROM mediconnect_patient_provider.doctor_profiles) AS pp_doctors;
  ```
- **Rollback Steps:** Revert service connection strings to shared database.

---

### Wave 2 — Appointment & Scheduling Extraction
- **Preconditions:** Wave 1 validated; internal verification endpoints live on Patient & Provider.
- **Target Database:** `mediconnect_appointment`.
- **Schema & Data Migration:**
  1. Replicate `appointments`, `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`.
  2. Deploy physical `outbox_events` table in `mediconnect_appointment`.
  3. Update Appointment Service to query Patient & Provider API for doctor/patient status checks.
- **Validation:** Execute multi-threaded double-booking concurrency test suite against `mediconnect_appointment`.
- **Rollback Steps:** Re-point Appointment Service to shared database; replay any appointments booked during window via Outbox log.

---

### Wave 3 — Clinical Records Extraction
- **Preconditions:** Wave 2 validated.
- **Target Database:** `mediconnect_clinical`.
- **Schema & Data Migration:**
  1. Replicate `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs`.
  2. Preserve internal foreign keys (`prescriptions -> consultations`, `prescription_items -> prescriptions`).
  3. Replace physical `appointment_id` FK with logical index and API pre-validation via `GET /api/v1/internal/appointments/{id}`.
- **Validation:**
  ```sql
  -- Verify document hash integrity
  SELECT COUNT(*) FROM mediconnect_clinical.prescription_documents WHERE document_hash IS NULL;
  -- Must return 0
  ```
- **Rollback Steps:** Re-point Clinical Service connection string to shared database.

---

### Wave 4 — Supporting Services (Notification & Telehealth)
- **Preconditions:** Waves 1–3 complete.
- **Target Databases:** `mediconnect_notification`, `mediconnect_telehealth`.
- **Schema & Data Migration:**
  1. Ensure `mediconnect_notification` hosts `notifications`, `notification_preferences`, `notification_templates`, `notification_delivery_attempts`, and `consumed_events`.
  2. Ensure `mediconnect_telehealth` hosts `telehealth_sessions`, `session_participants`, `session_events`, `telehealth_webhook_events`, and `outbox_events`.
  3. Activate event-driven consumer pipelines for notification dispatch.
- **Validation:** Verify event deduplication in `consumed_events` by sending duplicate event UUIDs.

---

### Wave 5 — Financial Hardening (Billing Extraction & Idempotency Migration)
- **Preconditions:** Waves 1–4 complete.
- **Target Database:** `mediconnect_billing`.
- **Schema & Data Migration:**
  1. Replicate `invoices`, `invoice_items`, `payments`, `refunds`, `transactions`, `billing_webhook_events`, `outbox_events`.
  2. **Online DDL Execution:**
     ```sql
     ALTER TABLE mediconnect_billing.payments
     ADD CONSTRAINT uq_payments_patient_idempotency UNIQUE (patient_id, idempotency_key),
     ALGORITHM = INPLACE, LOCK = NONE;

     ALTER TABLE mediconnect_billing.payments
     DROP INDEX ix_payments_idempotency_key,
     ALGORITHM = INPLACE, LOCK = NONE;
     ```
  3. Deploy updated `payment_service.py` supporting composite tenant-scoped idempotency.
- **Validation:** Run concurrent payment test suite: verify User A and User B can safely use identical client keys without 409 conflict.
- **Rollback Steps:** Revert index via Online DDL; re-apply global unique constraint if needed.

---

### Wave 6 — Monolith Decoupling & Legacy Cleanup
- **Preconditions:** Waves 1–5 running stably in production for a minimum of 14 days with zero replication lag or orphaned records.
- **Actions:**
  1. Drop all legacy cross-service foreign keys on the shared legacy database:
     ```sql
     ALTER TABLE appointments DROP FOREIGN KEY fk_appointments_doctor_profile;
     ALTER TABLE appointments DROP FOREIGN KEY fk_appointments_patient_profile;
     ALTER TABLE consultations DROP FOREIGN KEY fk_consultations_appointment;
     ```
  2. Revoke write permissions from monolithic Django application on extracted microservice tables.
  3. Monolith reads extracted data strictly through microservice REST APIs.
- **Validation:** Confirm zero direct cross-schema queries in MySQL slow query log (`performance_schema.events_statements_summary_by_digest`).

