# Phase 8 Stage 2 — Authoritative MediConnect Database Inventory (38 Tables)

**Workspace:** `C:\Users\RIFA\Downloads\MediConnect-main`  
**Git Branch:** `feature/clinical-service`  
**Known Baseline HEAD:** `655878e2b4c3e4d3e1847642b0a1293df474b127`  
**Date:** 2026-11-24  
**Author:** Principal Database Architect & Migration Engineer  

---

## 1. Executive Summary & Inventory Reconciliation

Following the rigorous findings of the Phase 8 Stage 1 Independent Verification Audit, this document establishes the definitive, audited 38-table database inventory across all MediConnect services. 

Historical documentation previously cited 41 tables based on a prospective design matrix. Detailed code inspection of Django migrations, SQLAlchemy models, and live MySQL catalog metadata revealed that:
1. **22 tables** are migration-backed by historical Django migrations (`0001` through `0007`).
2. **16 tables** are standalone SQLAlchemy 2.0 ORM-defined tables implemented during microservice extraction.
3. **Exact Total:** **38 physical/implemented tables** ($22 + 16 = 38$).
4. **Resolution of Phantom/Prospective Entries:**
   - `hospital_holidays` (previously Row 15) is **NOT a table**. It is an API route compatibility alias in `services/appointment-service/src/api/v1/admin_schedules.py` that fans out holiday dates across active doctors into `doctor_holidays`.
   - `outbox_events (appointment)` (previously Row 17) is an architectural pattern, not yet implemented in `appointment-service/src/models.py`.
   - `outbox_events (clinical)` (previously Row 24) is an architectural pattern, not yet implemented in `clinical-service/app/models/`.
   - Physical `outbox_events` tables exist exclusively in **Telehealth Service** and **Billing Service** as separate service-local tables.

---

## 2. Master 38-Table Authoritative Inventory

| # | Table Name | Current Owner | Future Owner | Source | Physical Status | Primary Key | Foreign Keys (Physical) | Unique Constraints | Indexes | Migration Requirement | Notes & Operational Risk |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Identity Service (8001)** | | | | | | | | | | | |
| 1 | `roles` | Monolith / Identity | Identity Service | Django accounts 0001 | Migration-backed | `id` (BIGINT) | None | `name` | `name` | Extract to `mediconnect_identity` | Static role catalog (Admin, Doctor, Patient, Receptionist) |
| 2 | `users` | Monolith / Identity | Identity Service | Django accounts 0001 | Migration-backed | `id` (BIGINT) | None | `email` | `email`, `is_active` | Extract to `mediconnect_identity` | Core authentication credential table. High dependency by all peer services. |
| 3 | `user_roles` | Monolith / Identity | Identity Service | Django accounts 0001 | Migration-backed | `id` (BIGINT) | `user_id -> users.id`, `role_id -> roles.id` | `(user_id, role_id)` | `user_id`, `role_id` | Extract to `mediconnect_identity` | Junction table for RBAC. |
| **Patient & Provider Service (8002)** | | | | | | | | | | | |
| 4 | `departments` | Monolith / P&P | Patient & Provider | Django core 0001 | Migration-backed | `id` (BIGINT) | None | `name`, `code` | `name`, `code` | Extract to `mediconnect_patient_provider` | Clinical departments (Cardiology, Neurology, etc.). |
| 5 | `specialities` | Monolith / P&P | Patient & Provider | Django core 0001 | Migration-backed | `id` (BIGINT) | None | `name` | `name` | Extract to `mediconnect_patient_provider` | Medical specialities master catalog. |
| 6 | `doctor_specialities` | Monolith / P&P | Patient & Provider | Django core 0001 | Migration-backed | `id` (BIGINT) | `doctor_id -> doctor_profiles.id`, `speciality_id -> specialities.id` | `(doctor_id, speciality_id)` | `doctor_id`, `speciality_id` | Extract to `mediconnect_patient_provider` | Junction table for doctor specializations. |
| 7 | `patient_profiles` | Monolith / P&P | Patient & Provider | Django core 0001 | Migration-backed | `id` (BIGINT) | `user_id -> users.id` (RESTRICT) | `user_id` | `user_id` | Decouple FK to `users.id`; extract to P&P DB | Patient demographic & clinical profile. Physical FK to Identity `users`. |
| 8 | `doctor_profiles` | Monolith / P&P | Patient & Provider | Django core 0001 | Migration-backed | `id` (BIGINT) | `user_id -> users.id`, `department_id -> departments.id` | `user_id`, `license_number` | `user_id`, `license_number`, `department_id` | Decouple FK to `users.id`; extract to P&P DB | Medical provider profile. Target of foreign keys from Appointment & Clinical. |
| 9 | `receptionist_profiles` | Monolith / P&P | Patient & Provider | Django core 0001 | Migration-backed | `id` (BIGINT) | `user_id -> users.id`, `department_id -> departments.id` | `user_id` | `user_id` | Decouple FK to `users.id`; extract to P&P DB | Hospital desk staff profile. |
| 10 | `admin_profiles` | Monolith / P&P | Patient & Provider | Django core 0007 | Migration-backed | `id` (BIGINT) | `user_id -> users.id` | `user_id` | `user_id` | Decouple FK to `users.id`; extract to P&P DB | System administrator profile. |
| **Appointment Service (8003)** | | | | | | | | | | | |
| 11 | `doctor_schedules` | Monolith / Appt | Appointment Service | Django core 0002 | Migration-backed | `id` (BIGINT) | `doctor_id -> doctor_profiles.id` | None | `(doctor_id, weekday)` | Decouple FK; extract to `mediconnect_appointment` | Weekly recurring provider availability shifts. |
| 12 | `doctor_breaks` | Monolith / Appt | Appointment Service | Django core 0002 | Migration-backed | `id` (BIGINT) | `doctor_id -> doctor_profiles.id` | None | `(doctor_id, weekday)` | Decouple FK; extract to `mediconnect_appointment` | Daily recurring shift break intervals. |
| 13 | `doctor_holidays` | Monolith / Appt | Appointment Service | Django core 0002 | Migration-backed | `id` (BIGINT) | `doctor_id -> doctor_profiles.id` | None | `(doctor_id, holiday_date)` | Decouple FK; extract to `mediconnect_appointment` | Specific calendar closure dates. Target of `/hospital-holidays` fanout. |
| 14 | `doctor_unavailable_periods` | Monolith / Appt | Appointment Service | Django core 0002 | Migration-backed | `id` (BIGINT) | `doctor_id -> doctor_profiles.id` | None | `(doctor_id, start_time)` | Decouple FK; extract to `mediconnect_appointment` | Ad-hoc unavailabilities / emergency leaves. |
| 15 | `appointments` | Monolith / Appt | Appointment Service | Django core 0002 | Migration-backed | `id` (BIGINT) | `doctor_id -> doctor_profiles.id`, `patient_id -> patient_profiles.id` | None | `(doctor_id, appointment_date, start_time)`, `patient_id`, `status` | Decouple FKs to Doctor/Patient; extract to Appt DB | High-concurrency booking table. Enforces row locks for double-booking prevention. |
| **Clinical Service (8004)** | | | | | | | | | | | |
| 16 | `consultations` | Monolith / Clinical | Clinical Service | Django core 0004 | Migration-backed | `id` (BIGINT) | `appointment_id -> appointments.id`, `doctor_id -> doctor_profiles.id`, `patient_id -> patient_profiles.id` | `appointment_id` | `appointment_id`, `doctor_id`, `patient_id`, `consultation_date` | Decouple FKs; extract to `mediconnect_clinical` | Encounters and clinical observations. Append-only business semantics. |
| 17 | `consultation_amendments` | Monolith / Clinical | Clinical Service | Django core 0004 | Migration-backed | `id` (BIGINT) | `consultation_id -> consultations.id`, `amended_by_id -> users.id` | None | `consultation_id` | Decouple FK to `users.id`; extract to Clinical DB | Audit-compliant clinical addenda. |
| 18 | `prescriptions` | Monolith / Clinical | Clinical Service | Django core 0004 | Migration-backed | `id` (BIGINT) | `consultation_id -> consultations.id`, `doctor_id -> doctor_profiles.id`, `patient_id -> patient_profiles.id` | None | `consultation_id`, `doctor_id`, `patient_id` | Decouple FKs; extract to Clinical DB | Medication orders tied to consultation. |
| 19 | `prescription_items` | Monolith / Clinical | Clinical Service | Django core 0004 | Migration-backed | `id` (BIGINT) | `prescription_id -> prescriptions.id` | None | `prescription_id` | Retain internal cascade; extract to Clinical DB | Medication dosage, frequency, and instructions. |
| 20 | `prescription_documents` | Monolith / Clinical | Clinical Service | Django core 0004 | Migration-backed | `id` (BIGINT) | `prescription_id -> prescriptions.id` | `document_hash` | `prescription_id`, `document_hash` | Extract to Clinical DB | Tamper-evident PDF SHA-256 digests. |
| 21 | `clinical_audit_logs` | Monolith / Clinical | Clinical Service | Django core 0004 | Migration-backed | `id` (BIGINT) | `user_id -> users.id` | None | `user_id`, `action`, `timestamp` | Decouple FK to `users.id`; extract to Clinical DB | Immutable HIPAA/GDPR clinical record access logs. |
| **Notification Service (8005)** | | | | | | | | | | | |
| 22 | `notifications` | Monolith / Notif | Notification Service | Django core 0006 | Migration-backed | `id` (BIGINT) | `recipient_id -> users.id` | None | `recipient_id`, `status`, `created_at` | Decouple FK to `users.id`; extract to Notif DB | Core in-app notification dispatch log. |
| 23 | `notification_preferences` | Notification Service | Notification Service | Standalone ORM | ORM-defined | `id` (BIGINT) | None | `(user_id, channel, notification_type)` | `user_id` | Extract to `mediconnect_notification` | User opt-in/opt-out preferences per channel. Logical `user_id`. |
| 24 | `notification_templates` | Notification Service | Notification Service | Standalone ORM | ORM-defined | `id` (BIGINT) | None | `template_code` | `template_code` | Extract to `mediconnect_notification` | Jinja2 parameterized message templates. |
| 25 | `notification_delivery_attempts` | Notification Service | Notification Service | Standalone ORM | ORM-defined | `id` (BIGINT) | `notification_id -> notifications.id` | None | `notification_id`, `attempt_status` | Extract to `mediconnect_notification` | Delivery logs for email/SMS provider attempts. |
| 26 | `consumed_events` | Notification Service | Notification Service | Standalone ORM | ORM-defined | `id` (BIGINT) | None | `event_uuid` | `event_uuid`, `consumer_name`, `consumed_at` | Extract to `mediconnect_notification` | **Consumer Deduplication Ledger**. Idempotently rejects duplicate events. |
| **Telehealth Service (8006)** | | | | | | | | | | | |
| 27 | `telehealth_sessions` | Telehealth Service | Telehealth Service | Standalone ORM | ORM-defined | `id` (BIGINT) | None | `session_uuid`, `appointment_id` | `appointment_id`, `status` | Extract to `mediconnect_telehealth` | Logical `appointment_id`. WebRTC session lifecycle. |
| 28 | `session_participants` | Telehealth Service | Telehealth Service | Standalone ORM | ORM-defined | `id` (BIGINT) | `session_id -> telehealth_sessions.id` | None | `session_id`, `user_id` | Extract to `mediconnect_telehealth` | Participant join/leave audit log. Logical `user_id`. |
| 29 | `session_events` | Telehealth Service | Telehealth Service | Standalone ORM | ORM-defined | `id` (BIGINT) | `session_id -> telehealth_sessions.id` | None | `session_id`, `event_type` | Extract to `mediconnect_telehealth` | In-call telemetry events (audio/video mute, reconnects). |
| 30 | `telehealth_webhook_events` | Telehealth Service | Telehealth Service | Standalone ORM | ORM-defined | `id` (BIGINT) | None | `external_event_id` | `external_event_id`, `status` | Extract to `mediconnect_telehealth` | Provider webhook deduplication ledger (Daily.co/Twilio). |
| 31 | `outbox_events` (Telehealth) | Telehealth Service | Telehealth Service | Standalone ORM | ORM-defined | `id` (INT) | None | `event_uuid` | `(status, next_retry_at)`, `event_type` | Extract to `mediconnect_telehealth` | **Physical Outbox Ledger** for Telehealth Service events. |
| **Billing Service (8007)** | | | | | | | | | | | |
| 32 | `invoices` | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | None | `invoice_uuid`, `invoice_number` | `patient_id`, `appointment_id`, `status` | Extract to `mediconnect_billing` | Invoicing ledger. Logical `patient_id` and `appointment_id`. |
| 33 | `invoice_items` | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | `invoice_id -> invoices.id` (CASCADE) | None | `invoice_id` | Extract to `mediconnect_billing` | Line items and consultation fee charges. |
| 34 | `payments` | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | `invoice_id -> invoices.id` (CASCADE) | `payment_uuid`, `idempotency_key` | `invoice_id`, `patient_id`, `status`, `idempotency_key` | **Migrate unique index to (patient_id, idempotency_key)** | Financial payment intent & capture records. |
| 35 | `refunds` | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | `payment_id -> payments.id` (CASCADE) | `refund_uuid` | `payment_id`, `status` | Extract to `mediconnect_billing` | Partial and full refund disbursements. |
| 36 | `transactions` | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | `invoice_id -> invoices.id`, `payment_id -> payments.id` | `transaction_uuid` | `payment_id`, `invoice_id`, `transaction_type` | Extract to `mediconnect_billing` | Single-entry immutable audit ledger. |
| 37 | `billing_webhook_events` | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | None | `external_event_id` | `external_event_id`, `status` | Extract to `mediconnect_billing` | Stripe/Mock payment gateway webhook deduplication. |
| 38 | `outbox_events` (Billing) | Billing Service | Billing Service | Standalone ORM | ORM-defined | `id` (INT) | None | `event_uuid` | `(status, next_retry_at)`, `(status, claimed_at)` | Extract to `mediconnect_billing` | **Physical Outbox Ledger** for Billing events (`billing.payment.succeeded`, etc.). |

---

## 3. Discrepancy & Arithmetic Reconciliation

$$\begin{aligned}
\text{Django Migration-Defined (Apps: accounts, core)} &= 22 \\
\text{Standalone ORM-Defined (Services: Notif, Telehealth, Billing)} &= 16 \\
\hline
\mathbf{Total\ Verified\ Physical/Implemented\ Tables} &= \mathbf{38}
\end{aligned}$$

### Verification of Previously Disputed Tables
1. **`hospital_holidays`:** Confirmed non-existent. Inspected `services/appointment-service/src/models.py`; no class defines `__tablename__ = "hospital_holidays"`. Inspection of `services/appointment-service/tests/test_admin_schedules.py#L71-L85` proves `/hospital-holidays` is an API compatibility alias that writes into `doctor_holidays`.
2. **`outbox_events`:** Not a single shared table. There are **2 distinct physical implementations**:
   - `services/telehealth-service/app/models/outbox.py` defines `outbox_events` (Table #31).
   - `services/billing-service/app/models/outbox.py` defines `outbox_events` (Table #38).
   - Appointment and Clinical services have not yet created physical outbox tables; their inclusion in historical lists represented prospective design rows.
3. **`consumed_events`:** Exists exclusively in Notification Service (`services/notification-service/app/models/consumed_event.py`) as Table #26. It serves as an idempotent deduplication cache with a unique index on `event_uuid`.

This authoritative 38-table count serves as the immutable baseline for all subsequent Stage 2 deliverables.

