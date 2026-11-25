# Phase 7E Stage 7 — Database Ownership & Migration-Readiness Inventory

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Branch:** `feature/clinical-service`  
**HEAD Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Role:** Database Architect, Principal Backend Engineer, Security Auditor  

---

## 1. Executive Summary

This inventory establishes an authoritative, comprehensive audit of all database tables across the seven MediConnect microservices. It resolves discrepancies between legacy Django migrations, current SQLAlchemy ORM models, physical database verification boundaries, and future production migration requirements.

### Taxonomy Classification
Every table is strictly classified into one of four categories:
1. **Migration-defined:** Exists in historical Django migrations (`0001` through `0007`) in `backend/django_app/apps/`.
2. **ORM-defined:** Defined in SQLAlchemy 2.0 declarative models in the microservices codebase, tested via isolated in-memory SQLite engines, but not yet present in a Django migration.
3. **Physically verified:** Verified via live database catalog inspection (`SHOW TABLES`).  
   *(Safety Note: Per Global Safety Rule #7 & #8, live connections to MySQL port 3306 are strictly prohibited. In-memory SQLite tables are physically verified during automated test execution; live MySQL verification must follow the documented zero-risk offline read-only verification procedure).*
4. **Proposed:** Designed architectural schema enhancements (e.g. scoped composite uniqueness constraints, dedicated per-service schemas).

---

## 2. Master Table Inventory Across Seven Services

```
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| #  | Table Name                  | Owning Microservice           | Primary Key        | Status Taxonomy     |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 1  | roles                       | Identity (8001)               | id (BIGINT)        | Migration-defined   |
| 2  | users                       | Identity (8001)               | id (BIGINT)        | Migration-defined   |
| 3  | user_roles                  | Identity (8001)               | id (BIGINT)        | Migration-defined   |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 4  | departments                 | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
| 5  | specialities                | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
| 6  | patient_profiles            | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
| 7  | doctor_profiles             | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
| 8  | doctor_specialities         | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
| 9  | receptionist_profiles       | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
| 10 | admin_profiles              | Patient & Provider (8002)     | id (BIGINT)        | Migration-defined   |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 11 | doctor_schedules            | Appointment (8003)            | id (BIGINT)        | Migration-defined   |
| 12 | doctor_breaks               | Appointment (8003)            | id (BIGINT)        | Migration-defined   |
| 13 | doctor_holidays             | Appointment (8003)            | id (BIGINT)        | Migration-defined   |
| 14 | doctor_unavailable_periods  | Appointment (8003)            | id (BIGINT)        | Migration-defined   |
| 15 | hospital_holidays           | Appointment (8003)            | id (BIGINT)        | Migration-defined   |
| 16 | appointments                | Appointment (8003)            | id (BIGINT)        | Migration-defined   |
| 17 | outbox_events (appointment) | Appointment (8003)            | id (INT/BIGINT)    | Proposed / ORM      |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 18 | consultations               | Clinical (8004)               | id (BIGINT)        | Migration-defined   |
| 19 | consultation_amendments     | Clinical (8004)               | id (BIGINT)        | Migration-defined   |
| 20 | prescriptions               | Clinical (8004)               | id (BIGINT)        | Migration-defined   |
| 21 | prescription_items          | Clinical (8004)               | id (BIGINT)        | Migration-defined   |
| 22 | prescription_documents      | Clinical (8004)               | id (BIGINT)        | Migration-defined   |
| 23 | clinical_audit_logs         | Clinical (8004)               | id (BIGINT)        | Migration-defined   |
| 24 | outbox_events (clinical)    | Clinical (8004)               | id (INT/BIGINT)    | Proposed / ORM      |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 25 | notifications               | Notification (8005)           | id (BIGINT)        | Migration-defined   |
| 26 | notification_preferences    | Notification (8005)           | id (BIGINT)        | ORM-defined         |
| 27 | notification_templates      | Notification (8005)           | id (BIGINT)        | ORM-defined         |
| 28 | notification_delivery_att.  | Notification (8005)           | id (BIGINT)        | ORM-defined         |
| 29 | consumed_events             | Notification (8005)           | id (BIGINT)        | ORM-defined         |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 30 | telehealth_sessions         | Telehealth (8006)             | id (BIGINT)        | ORM-defined         |
| 31 | session_participants        | Telehealth (8006)             | id (BIGINT)        | ORM-defined         |
| 32 | session_events              | Telehealth (8006)             | id (BIGINT)        | ORM-defined         |
| 33 | telehealth_webhook_events   | Telehealth (8006)             | id (BIGINT)        | ORM-defined         |
| 34 | outbox_events (telehealth)  | Telehealth (8006)             | id (INT)           | ORM-defined         |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
| 35 | invoices                    | Billing (8007)                | id (INT)           | ORM-defined         |
| 36 | invoice_items               | Billing (8007)                | id (INT)           | ORM-defined         |
| 37 | payments                    | Billing (8007)                | id (INT)           | ORM-defined         |
| 38 | refunds                     | Billing (8007)                | id (INT)           | ORM-defined         |
| 39 | transactions                | Billing (8007)                | id (INT)           | ORM-defined         |
| 40 | billing_webhook_events      | Billing (8007)                | id (INT)           | ORM-defined         |
| 41 | outbox_events (billing)     | Billing (8007)                | id (INT)           | ORM-defined         |
+----+-----------------------------+-------------------------------+--------------------+---------------------+
```

---

## 3. Authoritative Service Ownership Matrix

| Owning Service | Authoritative Tables | Exclusive Write Authority | Read Consumers | Invariants Enforced |
|---|---|---|---|---|
| **Identity Service (8001)** | `users`, `roles`, `user_roles` | Identity Service ONLY | All 6 peer services | User credentials, JWT signing, password hashes. |
| **Patient & Provider (8002)** | `patient_profiles`, `doctor_profiles`, `departments`, `specialities`, `receptionist_profiles`, `admin_profiles` | Patient & Provider ONLY | Appointment, Clinical, Billing, Telehealth | Medical licensure, departmental assignment, patient demographics. |
| **Appointment Service (8003)** | `appointments`, `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `hospital_holidays`, `doctor_unavailable_periods`, `outbox_events` | Appointment Service ONLY | Clinical, Telehealth, Billing, Patient/Doctor portals | **Sole writer of appointments**. Clinical Service must NEVER write appointment records directly. Overlap prevention, schedule locking. |
| **Clinical Service (8004)** | `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs`, `outbox_events` | Clinical Service ONLY | Patient, Doctor, Audit | Append-only clinical notes, tamper-evident SHA-256 prescription documents, immutable audit log. |
| **Notification Service (8005)** | `notifications`, `notification_preferences`, `notification_templates`, `notification_delivery_attempts`, `consumed_events` | Notification Service ONLY | Users (In-App), Admin | Channel dispatch, template rendering, deduplication, patient privacy (zero diagnostic data in notification payloads). |
| **Telehealth Service (8006)** | `telehealth_sessions`, `session_participants`, `session_events`, `telehealth_webhook_events`, `outbox_events` | Telehealth Service ONLY | Doctor, Patient (Video consultation) | Validates appointments via Appointment Service internal API. Zero video recording storage. Webhook replay protection. |
| **Billing Service (8007)** | `invoices`, `invoice_items`, `payments`, `refunds`, `transactions`, `billing_webhook_events`, `outbox_events` | Billing Service ONLY | Patient, Admin, Accounting | Validates appointments via Appointment Service. Financial ledger atomicity. Idempotent payment intent recovery. |

---

## 4. Cross-Service References & Foreign Key Boundaries

### A. Existing Physical Foreign Keys (Django Legacy Schema)
The legacy schema on shared MySQL preserves physical constraints across services:
- `patient_profiles.user_id` $\rightarrow$ `users.id` (`ON DELETE CASCADE`)
- `doctor_profiles.user_id` $\rightarrow$ `users.id` (`ON DELETE CASCADE`)
- `appointments.patient_id` $\rightarrow$ `patient_profiles.id` (`ON DELETE PROTECT`)
- `appointments.doctor_id` $\rightarrow$ `doctor_profiles.id` (`ON DELETE PROTECT`)
- `consultations.appointment_id` $\rightarrow$ `appointments.id` (`ON DELETE PROTECT`)
- `consultations.patient_id` $\rightarrow$ `patient_profiles.id` (`ON DELETE PROTECT`)
- `consultations.doctor_id` $\rightarrow$ `doctor_profiles.id` (`ON DELETE PROTECT`)
- `prescriptions.consultation_id` $\rightarrow$ `consultations.id` (`ON DELETE PROTECT`)
- `notifications.user_id` $\rightarrow$ `users.id` (`ON DELETE CASCADE`)

### B. Logical Cross-Service References (Phase 7 Modern Architecture)
For new microservices, hard database-level foreign keys are replaced with **logical references validated over authenticated internal REST APIs**:
- `invoices.patient_id` $\rightarrow$ logical reference to Patient Profile. Validated via `PatientServiceClient`.
- `invoices.appointment_id` $\rightarrow$ logical reference to Appointment. Validated via `AppointmentServiceClient.get_appointment(appointment_id)`.
- `telehealth_sessions.appointment_id` $\rightarrow$ logical reference to Appointment. Validated via `AppointmentServiceClient.get_appointment(appointment_id)`.
- `outbox_events.payload.user_id` $\rightarrow$ logical reference to User. Delivered to Notification Service.

---

## 5. Required Migrations and Schema Gaps

### A. Tables Requiring Deployment to Shared MySQL
While tables 1–25 are present in historical migrations `0001`–`0007`, the following tables are **ORM-defined only** and must be deployed in a future scheduled maintenance window:
1. `notification_preferences`
2. `notification_templates`
3. `notification_delivery_attempts`
4. `consumed_events` (Notification Service)
5. `telehealth_sessions`
6. `session_participants`
7. `session_events`
8. `telehealth_webhook_events`
9. `invoices`
10. `invoice_items`
11. `payments`
12. `refunds`
13. `transactions`
14. `billing_webhook_events`
15. `outbox_events` (Billing Service)
16. `outbox_events` (Telehealth Service)

### B. Payment Idempotency-Key Uniqueness Scope
- **Current State:** `payments.idempotency_key` has a global `UNIQUE` constraint.
- **Identified Risk:** Cross-tenant collision / key-squatting if clients generate non-unique keys.
- **Migration Design:** Drop global index `ix_payments_idempotency_key` and add composite constraint `UNIQUE (patient_id, idempotency_key)`.

---

## 6. Offline Read-Only Verification Procedure (For Shared MySQL)

When read-only database credentials become available, execute this safe query to verify live table presence without DDL or locks:
```sql
SELECT TABLE_NAME, TABLE_ROWS, CREATE_TIME 
FROM information_schema.TABLES 
WHERE TABLE_SCHEMA = 'mediconnect' 
ORDER BY TABLE_NAME;
```
*(DO NOT execute against port 3306 until explicitly authorized).*

