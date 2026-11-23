# MediConnect — Existing Architecture Audit Report

**Document ID:** MEDICONNECT-ARCH-001  
**Phase:** Phase 1 — Repository Audit  
**Status:** Approved for Architectural Review  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Summary

MediConnect is an enterprise-grade digital healthcare platform engineered to handle hospital patient registration, physician profiling, multi-department taxonomy, schedule management, concurrency-safe appointment booking, electronic clinical consultation notes, prescription issuance with PDF generation, and in-app notifications.

The current implementation is structured as a **hybrid monolithic architecture** combining:
1. A **Django Web Application** serving server-rendered HTML5 templates, managing native session-based authentication, and functioning as the **single authoritative owner of the database schema and migrations**.
2. A **FastAPI REST API Engine** exposing high-performance, asynchronous REST endpoints rooted at `/api/v1` for frontend integration, API consumers, and Swagger/OpenAPI documentation.
3. A **Shared Domain Layer** (`backend/shared`) housing domain services, role-based access control (RBAC) matrices, database connection utilities, and validation logic.
4. A **Single Relational Database** powered by MySQL 8.0/8.4 (InnoDB), containing 22 relational tables managed strictly via Django ORM migrations.

While modular internally, the current codebase couples all healthcare domains into a single deployment unit sharing process space, runtime dependencies, and direct database access.

---

## 2. Codebase Organization & Directory Structure

The repository structure inspected during the audit is detailed below:

```
MediConnect/
├── backend/
│   ├── django_app/                     # Authoritative schema owner & template portal
│   │   ├── apps/
│   │   │   ├── accounts/               # User, Role, UserRole models, views, admin, commands
│   │   │   └── core/                   # 19 domain models, web controllers, forms, context processors
│   │   ├── config/                     # settings.py, urls.py, asgi.py, wsgi.py
│   │   └── manage.py                   # Authoritative migration runner
│   │
│   ├── fastapi_app/                    # Asynchronous REST API layer
│   │   ├── api/v1/                     # 16 route modules mounted at /api/v1
│   │   │   ├── health.py               # Liveness & readiness probes
│   │   │   ├── auth.py                 # Identity & token issuance contract
│   │   │   ├── departments.py          # Clinical departments & specialities
│   │   │   ├── doctors.py              # Doctor search & directory
│   │   │   ├── patients.py             # Patient demographics & medical records
│   │   │   ├── schedules.py            # Doctor working shifts & breaks
│   │   │   ├── availability.py         # Real-time slot calculation
│   │   │   ├── appointments.py         # Concurrency-safe appointment booking
│   │   │   ├── admin_users.py          # Administrator user lifecycle
│   │   │   ├── admin_doctors.py        # Administrator doctor credentials
│   │   │   ├── admin_schedules.py      # Administrator scheduling & holidays
│   │   │   ├── admin_appointments.py   # Administrator appointment oversight
│   │   │   ├── consultations.py        # Clinical encounters & amendments
│   │   │   ├── prescriptions.py        # Electronic prescriptions & PDF download
│   │   │   ├── notifications.py        # In-app notifications & read receipts
│   │   │   ├── reports.py              # Operational KPIs & CSV export
│   │   │   └── router.py               # Aggregated API v1 router
│   │   ├── core/                       # config.py, exceptions.py
│   │   ├── dependencies/               # auth.py (Bearer token parsing & RBAC)
│   │   ├── schemas/                    # Pydantic v2 DTOs (common, profile, scheduling, admin_appointments)
│   │   └── main.py                     # FastAPI entry point & Django bootstrap
│   │
│   ├── shared/                         # Common business logic & database access
│   │   ├── database/                   # connection.py (PyMySQL connection manager & health checks)
│   │   ├── permissions/                # rbac.py (RoleEnum, role hierarchy, clinical privacy rules)
│   │   ├── services/                   # 13 authoritative shared service classes
│   │   │   ├── auth_service.py         # PBKDF2 hashing & HMAC token signing
│   │   │   ├── user_service.py         # User queries & admin provisioning
│   │   │   ├── department_service.py   # Department & speciality management
│   │   │   ├── profile_service.py      # Patient, doctor, receptionist profiles
│   │   │   ├── patient_service.py      # Patient administration & records
│   │   │   ├── scheduling_service.py   # Working shifts, breaks, holidays, slot generator
│   │   │   ├── appointment_service.py  # Concurrency row-locking booking engine
│   │   │   ├── consultation_service.py # Encounter lifecycle & amendments
│   │   │   ├── prescription_service.py # Rx drafting, issuance, cancellation
│   │   │   ├── prescription_document_service.py # ReportLab PDF & SHA-256 integrity
│   │   │   ├── clinical_audit_service.py        # Append-only audit logging
│   │   │   ├── notification_service.py          # In-app alerts & deduplication
│   │   │   └── report_service.py       # Operational aggregations & exports
│   │   └── utils/                      # responses.py, validators.py
│   └── requirements.txt                # Unified project dependencies
│
├── frontend/                           # Server-rendered web interface
│   ├── templates/                      # Django HTML5 templates extending base.html
│   │   ├── base.html                   # Master responsive layout, navigation, alert banners
│   │   ├── auth/                       # login.html, register.html
│   │   ├── patient/                    # dashboard, appointments, book, history, prescriptions, profile
│   │   ├── doctor/                     # dashboard, consultation_workspace, schedule, profile
│   │   ├── admin/                      # dashboard, departments, doctors, schedules, appointments, patients, reports
│   │   └── receptionist/               # dashboard, appointments, patients, profile
│   └── static/                         # CSS design system (style.css), JS handlers (main.js)
│
├── database/                           # SQL bootstrap & conventions
│   ├── init.sql                        # Container initialization (mediconnect & test_mediconnect)
│   ├── init_test_db.sql                # Dedicated test database user permissions
│   └── mediconnect_schema.sql          # Authoritative DDL matching Django migrations
│
├── storage/                            # Protected filesystem storage
│   └── prescriptions/                  # Digital prescription PDFs
│
├── tests/                              # Comprehensive automated test suite
│   ├── conftest.py                     # Strict test DB isolation guard (test_mediconnect)
│   ├── backend/                        # 20 test files covering all domains
│   └── integration/                    # test_database.py (connectivity & foreign keys)
│
├── scripts/                            # PowerShell & shell orchestration
│   ├── setup.ps1                       # Environment bootstrap & dependency installer
│   ├── start_backend.ps1               # FastAPI runner (Port 8000)
│   ├── start_django.ps1                # Django runner (Port 8080)
│   ├── wait_for_db.py                  # PyMySQL connection readiness poller
│   └── query_db.py                     # Database inspection CLI
│
├── Dockerfile                          # Multi-stage image running Django or FastAPI
└── docker-compose.yml                  # Full-stack composition (MySQL, Django, FastAPI)
```

---

## 3. Existing Database Architecture & Model Analysis

The single MySQL 8.4 database (`mediconnect`) holds 22 domain tables managed strictly through Django ORM migrations (`backend/django_app/apps/*/migrations/`).

```
+---------------------------------------------------------------------------------------------------+
|                                      MYSQL 8.4 (mediconnect)                                       |
+---------------------------------------------------------------------------------------------------+
|  IDENTITY & RBAC          |  PATIENTS & PROVIDERS       |  SCHEDULING & BOOKINGS  |  CLINICAL & RX |
|---------------------------+-----------------------------+-------------------------+----------------|
|  - users                  |  - departments              |  - doctor_schedules     | - consultations|
|  - roles                  |  - specialities             |  - doctor_breaks        | - consultation_|
|  - user_roles             |  - patient_profiles         |  - doctor_holidays      |   amendments   |
|                           |  - doctor_profiles          |  - doctor_unavailable_  | - prescriptions|
|                           |  - doctor_specialities      |    periods              | - prescription_|
|                           |  - receptionist_profiles    |  - appointments         |   items        |
|                           |  - admin_profiles           |                         | - prescription_|
|                           |                             |                         |   documents    |
|                           |                             |                         | - clinical_    |
|                           |                             |                         |   audit_logs   |
|                           +-----------------------------+-------------------------+----------------|
|                           |  SUPPORTING / CROSS-CUTTING: notifications                             |
+---------------------------------------------------------------------------------------------------+
```

### Table Schema Breakdown

1. **`roles`**: System roles (`PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`).
2. **`users`**: Core user credentials, password hash (PBKDF2-SHA256), email, status flags.
3. **`user_roles`**: Association table mapping users to roles with audit fields (`assigned_by`, `assigned_at`).
4. **`departments`**: Clinical units (e.g. Cardiology, Pediatrics) with unique code and head doctor reference.
5. **`specialities`**: Medical sub-disciplines linked to parent department.
6. **`patient_profiles`**: 1-to-1 extension of `users` with DOB, gender, blood group, emergency contacts, medical history summary.
7. **`doctor_profiles`**: 1-to-1 extension of `users` with license number, consultation fees, bio, qualifications, telehealth flag.
8. **`doctor_specialities`**: M-to-N mapping between doctors and specialities with `is_primary` flag.
9. **`receptionist_profiles`**: 1-to-1 extension of `users` with staff ID, desk location, shift details.
10. **`admin_profiles`**: 1-to-1 extension of `users` with employee ID, department access scope, master admin flag.
11. **`doctor_schedules`**: Recurring weekly working hours by weekday (0=Mon to 6=Sun) and slot duration.
12. **`doctor_breaks`**: Scheduled recurring intervals (e.g., lunch) blocking slot generation.
13. **`doctor_holidays`**: Full calendar day closures/leaves for individual physicians.
14. **`doctor_unavailable_periods`**: Specific datetime ranges blocking booking (e.g., surgeries, conferences).
15. **`appointments`**: Patient-Doctor bookings (`IN_PERSON`, `TELEHEALTH`) with lifecycle states (`PENDING`, `CONFIRMED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`, `NO_SHOW`).
16. **`consultations`**: 1-to-1 clinical encounter record linked to appointment; captures chief complaint, clinical examination, diagnosis, treatment plan.
17. **`consultation_amendments`**: Append-only addenda tracking post-completion clinical note revisions.
18. **`prescriptions`**: Electronic medication prescription (`DRAFT` -> `ISSUED` -> `CANCELLED`).
19. **`prescription_items`**: Individual prescribed drug entries (drug name, strength, dosage, route, frequency, duration, quantity).
20. **`prescription_documents`**: Metadata for generated PDF documents (UUID, SHA-256 checksum, file path, size).
21. **`clinical_audit_logs`**: Append-only tamper-resistant clinical event audit trail with database-level trigger guards.
22. **`notifications`**: In-app notifications with deterministic `deduplication_key` constraint for idempotency.

---

## 4. Authentication, Authorization & Security Architecture

### 4.1. Dual Authentication Paths
- **Django Web Portal**: Employs native Django session cookies (`sessionid`), CSRF token verification (`csrftoken`), and PBKDF2-SHA256 password hashing.
- **FastAPI REST Layer**: Employs Bearer token authentication via `Authorization: Bearer <token>`. Tokens are URL-safe base64-encoded JSON payloads signed with HMAC-SHA256 using `DJANGO_SECRET_KEY` via `AuthService.generate_token()`:
  - Token payload: `{"sub": "<user_id>", "username": "<username>", "roles": [...], "exp": <timestamp>}`.
  - Signature validation: Checked in `AuthService.decode_and_validate_token()` using constant-time comparison (`hmac.compare_digest`).

### 4.2. Role-Based Access Control (RBAC) Matrix
The canonical roles defined in `shared.permissions.rbac.RoleEnum` are:
1. `PATIENT`: Access to own profile, appointment booking, own consultation history, and issued prescriptions.
2. `DOCTOR`: Access to assigned schedules, patient queue, consultation documentation workspace, and prescription drafting/issuance.
3. `ADMIN`: Full operational governance over departments, staff credentials, schedules, hospital-wide appointments, and analytics.
4. `RECEPTIONIST`: Front-desk operations, patient registration, appointment booking/cancellation on behalf of patients.

### 4.3. Clinical Privacy Invariant (HIPAA / GDPR Alignment)
A strict security invariant is enforced across `backend/shared/permissions/rbac.py` and `backend/shared/services/consultation_service.py`:
- Administrators and Receptionists are strictly forbidden from viewing confidential clinical notes, diagnoses, and medical histories.
- Only the **treating physician** assigned to the encounter and the **patient owner** are permitted to read raw consultation documentation and prescriptions.
- Operational and administrative endpoints explicitly redact or mask clinical details (`[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]`).

---

## 5. Core Business Workflows & Concurrency Safeguards

### 5.1. Concurrency-Safe Appointment Booking
Double-booking prevention is implemented in `AppointmentService.book_appointment()` using **pessimistic row-level locking**:
1. Wraps the entire check-and-book workflow in `transaction.atomic()`.
2. Executes `DoctorProfile.objects.select_for_update().filter(id=doctor_id, is_active=True).first()` to serialize concurrent booking attempts for the same doctor.
3. Re-validates active department status, holidays, weekday working shifts, breaks, and unavailable intervals.
4. Performs an atomic conflict query:
   ```python
   Appointment.objects.filter(
       doctor_id=doctor_id,
       appointment_date=appointment_date,
       status__in=["CONFIRMED", "IN_PROGRESS"],
       start_time__lt=end_time,
       end_time__gt=start_time
   ).exists()
   ```
5. Inserts the new appointment record and commits the transaction, releasing the lock.

### 5.2. Clinical Consultation Lifecycle
Implemented in `ConsultationService`:
- Starts with `CONSULTATION_START` action by the treating doctor, transitioning appointment status to `IN_PROGRESS`.
- Implements idempotency: if a consultation already exists for the appointment, the existing record is returned.
- Upon completion (`CONSULTATION_COMPLETE`), status becomes `COMPLETED` and notes become read-only.
- Subsequent changes require a `ConsultationAmendment` record, preserving historical clinical integrity.

### 5.3. Prescription Lifecycle & Document Security
Implemented in `PrescriptionService` and `PrescriptionDocumentService`:
- States: `DRAFT` -> `ISSUED` -> `CANCELLED`.
- Once `ISSUED`, prescriptions cannot be edited.
- A tamper-evident PDF is generated via ReportLab with running page numbers, Rx identifier, and metadata.
- A SHA-256 checksum is calculated and stored in `prescription_documents`.
- File download endpoints verify that the current SHA-256 matches the database checksum prior to streaming.

### 5.4. Clinical Audit Engine
Implemented in `ClinicalAuditService`:
- Writes append-only records to `clinical_audit_logs`.
- Protected by both Python-level exceptions in `save()`/`delete()` and MySQL triggers (`trg_clinical_audit_no_update`, `trg_clinical_audit_no_delete`).

### 5.5. In-App Notifications
Implemented in `NotificationService`:
- Persists user notifications with deterministic deduplication (`deduplication_key`).
- Handles database savepoints gracefully to prevent breaking outer transactions.

---

## 6. Dockerization & Current Deployment Topology

The existing system uses a single unified `Dockerfile` and `docker-compose.yml`:
- `Dockerfile`: Multi-stage Debian-slim image installing `build-essential`, `default-libmysqlclient-dev`, and Python dependencies from `requirements.txt`.
- `docker-compose.yml`: Launches 3 containers:
  1. `mediconnect-mysql`: MySQL 8.0 on port 3306.
  2. `mediconnect-django`: Runs Django server on port 8080.
  3. `mediconnect-fastapi`: Runs Uvicorn on port 8000.
- Both application containers mount the same codebase and connect to the same MySQL container.

---

## 7. Testing Suite Audit

The repository contains 21 test suites in `tests/`:
- `tests/conftest.py`: Enforces strict database safety. Tests are barred from executing against `mediconnect` and will abort unless connected to `test_mediconnect`.
- Backend tests cover:
  - Authentication & tokens (`test_auth.py`)
  - Health & readiness probes (`test_health.py`)
  - Department taxonomy (`test_admin_departments.py`, `test_admin_departments_api.py`)
  - Doctor profiles & directory (`test_admin_doctors.py`, `test_profiles.py`)
  - Doctor availability & scheduling (`test_scheduling.py`, `test_admin_schedules.py`)
  - Concurrency booking & conflicts (`test_admin_appointments.py`, `test_department_booking_eligibility.py`)
  - Clinical encounters & notes (`test_clinical_foundation.py`, `test_consultation_workspace.py`)
  - Prescriptions & PDF checksums (`test_prescription_documents.py`)
  - Notifications & deduplication (`test_notification_service_unit.py`, `test_notification_api_unit.py`, `test_notification_views_unit.py`)
  - Integration connectivity (`test_database.py`)

---

## 8. Strengths & Architectural Debt of Current Implementation

### Strengths
1. **Clean Domain Separation**: Business logic is well-isolated in `backend/shared/services/` rather than tangled in view controllers.
2. **Defensive Concurrency**: Appointment booking uses robust pessimistic row locks (`select_for_update()`) and transaction boundaries.
3. **Clinical Governance**: Strong privacy model, immutable audit logs with SQL triggers, and SHA-256 document verification.
4. **Authoritative Migrations**: Single source of truth for database schema via Django ORM migrations.

### Architectural Debt / Bottlenecks
1. **Monolithic Process Coupling**: Both Django and FastAPI import the same Django ORM models directly in-process. Any code change requires redeploying the entire backend.
2. **Shared Database Cross-Coupling**: All domains write directly to the same database tables without service boundaries or network interfaces.
3. **In-Memory Token Verification**: FastAPI relies on HMAC-SHA256 tokens signed with `DJANGO_SECRET_KEY` rather than industry-standard JWTs with standard claims and distributed public key verification.
4. **Filesystem Document Storage**: Prescription PDFs are stored on a local container filesystem (`storage/prescriptions/`), which will fail in a multi-pod Kubernetes environment without shared block/file storage or cloud blob storage.
5. **No Independent Scalability**: High-throughput endpoints (e.g., slot availability search) cannot scale independently from heavy reporting or admin queries.

