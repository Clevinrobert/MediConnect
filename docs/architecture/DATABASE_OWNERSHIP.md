# MediConnect — Database Ownership & Data Evolution Strategy

**Document ID:** MEDICONNECT-ARCH-004  
**Revision:** 2.0 (Post-Audit Review & Corrections)  
**Phase:** Phase 1 — Architecture Specification & Refinements  
**Status:** Approved in Principle / Pending Final Review  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Summary & Strategy Principles

In accordance with enterprise microservice design and the project guidelines:
1. **Preserve Single Database & Schema:** We maintain the single existing MySQL 8.4 database (`mediconnect`) on Azure Database for MySQL Flexible Server.
2. **Preserve Current Django Migration History:** Migrations `0001` through `0007` remain the authoritative schema definition.
3. **Exclusive Logical Write Ownership:** Each microservice exclusively owns and writes to its subset of tables. Cross-service database writes are strictly prohibited.
4. **Preserve All Existing Foreign Keys:** No foreign key constraints will be dropped, altered, or removed during the transitional phase.
5. **Cross-Service Data Access via Internal APIs:** Microservices access data owned by other services via internal REST APIs, not direct cross-table joins.
6. **No Destructive Operations:** No database, table, or column will be dropped, truncated, reset, or overwritten.

---

## 2. Authoritative Table Ownership Matrix (22 Tables)

```
+-------------------------------------------------------------------------------------------------------------+
|                                    TABLE OWNERSHIP MATRIX (22 TABLES)                                       |
+------------------------------+---------------------------+------------------------+-------------------------+
| Owning Service / Module      | Owned Database Tables     | Primary Key            | Exclusive Write Authority|
+------------------------------+---------------------------+------------------------+-------------------------+
| 1. identity-service          | roles                     | id (BIGINT)            | identity-service ONLY   |
|    (3 Tables)                | users                     | id (BIGINT)            | identity-service ONLY   |
|                              | user_roles                | id (BIGINT)            | identity-service ONLY   |
+------------------------------+---------------------------+------------------------+-------------------------+
| 2. patient-provider-service  | departments               | id (BIGINT)            | patient-provider ONLY   |
|    (7 Tables)                | specialities              | id (BIGINT)            | patient-provider ONLY   |
|                              | patient_profiles          | id (BIGINT)            | patient-provider ONLY   |
|                              | doctor_profiles           | id (BIGINT)            | patient-provider ONLY   |
|                              | doctor_specialities       | id (BIGINT)            | patient-provider ONLY   |
|                              | receptionist_profiles     | id (BIGINT)            | patient-provider ONLY   |
|                              | admin_profiles            | id (BIGINT)            | patient-provider ONLY   |
+------------------------------+---------------------------+------------------------+-------------------------+
| 3. appointment-service       | doctor_schedules          | id (BIGINT)            | appointment-service ONLY|
|    (5 Tables)                | doctor_breaks             | id (BIGINT)            | appointment-service ONLY|
|                              | doctor_holidays           | id (BIGINT)            | appointment-service ONLY|
|                              | doctor_unavailable_periods| id (BIGINT)            | appointment-service ONLY|
|                              | appointments              | id (BIGINT)            | appointment-service ONLY|
+------------------------------+---------------------------+------------------------+-------------------------+
| 4. clinical-service          | consultations             | id (BIGINT)            | clinical-service ONLY   |
|    (6 Tables)                | consultation_amendments   | id (BIGINT)            | clinical-service ONLY   |
|                              | prescriptions             | id (BIGINT)            | clinical-service ONLY   |
|                              | prescription_items        | id (BIGINT)            | clinical-service ONLY   |
|                              | prescription_documents    | id (BIGINT)            | clinical-service ONLY   |
|                              | clinical_audit_logs       | id (BIGINT)            | clinical-service ONLY   |
+------------------------------+---------------------------+------------------------+-------------------------+
| 5. Supporting Capabilities   | notifications             | id (BIGINT)            | Supporting Notification |
|    (1 Table)                 |                           |                        | Module / Worker ONLY    |
+------------------------------+---------------------------+------------------------+-------------------------+
```

---

## 3. Comprehensive Inventory of Cross-Service Foreign Keys

The existing physical database schema contains foreign key relationships that span across service boundaries. During the transitional phase, **all foreign key constraints are strictly preserved in MySQL**:

```
+-----------------------------------------------------------------------------------------------------------------------------+
|                                    INVENTORY OF CROSS-SERVICE FOREIGN KEYS                                                  |
+------------------------------+-------------------+----------------------------+---------------+--------------+--------------+
| Source Table (Child)         | Source Column (FK)| Target Table (Parent)      | Target Column | ON DELETE    | Boundary Type|
+------------------------------+-------------------+----------------------------+---------------+--------------+--------------+
| user_roles                   | user_id           | users                      | id            | CASCADE      | Intra-Service|
| user_roles                   | role_id           | roles                      | id            | CASCADE      | Intra-Service|
| user_roles                   | assigned_by       | users                      | id            | SET NULL     | Intra-Service|
| specialities                 | department_id     | departments                | id            | CASCADE      | Intra-Service|
| departments                  | head_of_department| doctor_profiles            | id            | SET NULL     | Intra-Service|
| doctor_specialities          | doctor_id         | doctor_profiles            | id            | CASCADE      | Intra-Service|
| doctor_specialities          | speciality_id     | specialities               | id            | CASCADE      | Intra-Service|
+------------------------------+-------------------+----------------------------+---------------+--------------+--------------+
| patient_profiles             | user_id           | users                      | id            | CASCADE      | Cross-Service|
| doctor_profiles              | user_id           | users                      | id            | CASCADE      | Cross-Service|
| receptionist_profiles        | user_id           | users                      | id            | CASCADE      | Cross-Service|
| admin_profiles               | user_id           | users                      | id            | CASCADE      | Cross-Service|
| notifications                | user_id           | users                      | id            | CASCADE      | Cross-Service|
+------------------------------+-------------------+----------------------------+---------------+--------------+--------------+
| doctor_schedules             | doctor_id         | doctor_profiles            | id            | CASCADE      | Cross-Service|
| doctor_breaks                | doctor_id         | doctor_profiles            | id            | CASCADE      | Cross-Service|
| doctor_holidays              | doctor_id         | doctor_profiles            | id            | CASCADE      | Cross-Service|
| doctor_unavailable_periods   | doctor_id         | doctor_profiles            | id            | CASCADE      | Cross-Service|
| doctor_unavailable_periods   | created_by        | users                      | id            | SET NULL     | Cross-Service|
| appointments                 | patient_id        | patient_profiles           | id            | PROTECT      | Cross-Service|
| appointments                 | doctor_id         | doctor_profiles            | id            | PROTECT      | Cross-Service|
| appointments                 | cancelled_by      | users                      | id            | SET NULL     | Cross-Service|
| appointments                 | created_by        | users                      | id            | SET NULL     | Cross-Service|
+------------------------------+-------------------+----------------------------+---------------+--------------+--------------+
| consultations                | appointment_id    | appointments               | id            | PROTECT      | Cross-Service|
| consultations                | patient_id        | patient_profiles           | id            | PROTECT      | Cross-Service|
| consultations                | doctor_id         | doctor_profiles            | id            | PROTECT      | Cross-Service|
| consultation_amendments      | consultation_id   | consultations              | id            | PROTECT      | Intra-Service|
| consultation_amendments      | amended_by        | users                      | id            | PROTECT      | Cross-Service|
| prescriptions                | consultation_id   | consultations              | id            | PROTECT      | Intra-Service|
| prescriptions                | patient_id        | patient_profiles           | id            | PROTECT      | Cross-Service|
| prescriptions                | doctor_id         | doctor_profiles            | id            | PROTECT      | Cross-Service|
| prescriptions                | cancelled_by      | users                      | id            | SET NULL     | Cross-Service|
| prescription_items           | prescription_id   | prescriptions              | id            | PROTECT      | Intra-Service|
| prescription_documents       | prescription_id   | prescriptions              | id            | PROTECT      | Intra-Service|
| prescription_documents       | generated_by      | users                      | id            | SET NULL     | Cross-Service|
+------------------------------+-------------------+----------------------------+---------------+--------------+--------------+
```

---

## 4. Cross-Service Data Access Patterns

In the transitional shared-database architecture, direct SQL joins across service boundaries are eliminated in application code. Data access is governed by the following patterns:

```
[Service A: Requester] ──> Internal REST Call (HTTP GET) ──> [Service B: Owner] ──> Owned Tables
         │                                                            │
         └── In-Memory Hydration <── JSON Response Envelope <────────┘
```

### Concrete Access Patterns:
1. **Appointment Booking (`appointment-service` accesses `patient-provider-service`):**
   - When booking, `appointment-service` validates that `doctor_id` is active and department is active.
   - It performs an internal call: `GET http://patient-provider-service:8002/api/v1/doctors/{doctor_id}`.
   - It receives doctor fee, license, and active department status in JSON.
   - It executes the booking using only `doctor_id` and `patient_id` as foreign key IDs.
2. **Prescription PDF Generation (`clinical-service` accesses `patient-provider-service`):**
   - To render the PDF canvas, `clinical-service` needs patient name, DOB, and doctor credentials.
   - It calls `GET http://patient-provider-service:8002/api/v1/patients/{patient_id}` and `GET http://patient-provider-service:8002/api/v1/doctors/{doctor_id}`.
   - The data is combined in-memory on the ReportLab canvas.
3. **Notification Creation (`appointment-service` triggers `notification-module`):**
   - On appointment status change, `appointment-service` calls `POST http://patient-provider-service:8002/api/v1/notifications` with `user_id`, `title`, `message`, and deterministic `deduplication_key`.
   - The notification module persists the record directly in `notifications`.

---

## 5. Transitional Shared-Database vs. Future Database-per-Service Architecture

```
+-------------------------------------------------------------------------------------------------------------------+
|                                      ARCHITECTURE EVOLUTION COMPARISON                                            |
+------------------------------------+---------------------------------------+--------------------------------------+
| Dimension                          | Phase A: Transitional Shared-Database | Phase B: Future Database-per-Service  |
+------------------------------------+---------------------------------------+--------------------------------------+
| Physical Database Instance         | Single MySQL 8.4 Flexible Server      | 4 Separate Logical Schemas / DBs     |
| Database Schema Name               | mediconnect (Unified)                 | mediconnect_identity, mediconnect_...|
| Foreign Key Referential Integrity  | Enforced by MySQL InnoDB Engine       | Enforced at Application Service Level|
| Write Boundary                     | Logical: Restricted by Service Code   | Physical: Isolated DB Connection/User|
| Cross-Service Reads                | Internal REST APIs                    | Internal REST APIs & Cached Replicas |
| Data Migration Risk                | Near Zero (No DDL or data movement)   | Moderate (Requires data extraction)  |
| Migration Ordering                 | Single Authoritative Migration Chain  | Independent Migrations per Service   |
| Production Rollback Complexity     | Trivial (Application-level revert)    | Complex (Multi-schema rollback)      |
+------------------------------------+---------------------------------------+--------------------------------------+
```

### Why Phase A is Authoritative for Current Transition:
- **Zero Data Loss:** All existing records in `users`, `departments`, `appointments`, and `clinical_audit_logs` remain in their current tables.
- **Continuous Compliance:** Preserves database triggers `trg_clinical_audit_no_update` and `trg_clinical_audit_no_delete` without modification.
- **Tested Isolation:** Seamlessly integrates with the pytest isolation fixture (`conftest.py`), testing against `test_mediconnect`.

---

## 6. Migration Sequence & Authoritative Schema Management

All database schema evolutions remain strictly owned by Django ORM migrations located in `backend/django_app/apps/*/migrations/`:

| Step | Migration Identifier | Schema Changes Applied | Owning Target Service |
| :---: | :--- | :--- | :--- |
| 1 | `accounts.0001_initial` | `roles`, `users`, `user_roles` | `identity-service` |
| 2 | `core.0001_initial` | `departments`, `specialities`, `patient_profiles`, `doctor_profiles`, `doctor_specialities`, `receptionist_profiles` | `patient-provider-service` |
| 3 | `core.0002_appointment_*` | `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`, `appointments` | `appointment-service` |
| 4 | `core.0003_alter_appointment_*` | Foreign key `ON DELETE PROTECT` constraints | `appointment-service` |
| 5 | `core.0004_add_clinical_*` | `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs` | `clinical-service` |
| 6 | `core.0005_add_clinical_audit_triggers` | MySQL Triggers `trg_clinical_audit_no_update`, `trg_clinical_audit_no_delete` | `clinical-service` |
| 7 | `core.0006_add_notification_model` | `notifications` table with unique deduplication key constraint | Supporting Notification Module |
| 8 | `core.0007_adminprofile` | `admin_profiles` table | `patient-provider-service` |

### Migration Rules:
- During deployment, migrations are executed once by an initialization job or entrypoint script: `python backend/django_app/manage.py migrate --noinput`.
- No microservice runs its own DDL migrations on startup.
- Never run `makemigrations` or `migrate` against production without an architectural change request.
