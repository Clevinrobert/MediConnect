# MediConnect — Target Microservices Architecture on Azure AKS

**Document ID:** MEDICONNECT-ARCH-002  
**Revision:** 2.0 (Post-Audit Review & Corrections)  
**Phase:** Phase 1 — Architecture Specification & Refinements  
**Status:** Approved in Principle / Pending Final Review  
**Date:** November 2026  
**Auditor:** Senior Software & Azure Cloud Architect  

---

## 1. Executive Summary & Architectural Principles

The target MediConnect architecture transforms the hybrid monolithic codebase into a **production-oriented, minimal microservices architecture** engineered for deployment on **Microsoft Azure Kubernetes Service (AKS)**, backed by **Azure Database for MySQL Flexible Server** (MySQL 8.4) and **Azure Blob Storage**.

### Strict Architectural Guardrails
1. **Exactly Four Core Backend Microservices:**
   - `identity-service`
   - `patient-provider-service`
   - `appointment-service`
   - `clinical-service`
2. **One Dedicated Frontend Workload:**
   - `mediconnect-frontend` (Existing Django Templates, HTML5, CSS3, Vanilla JS).
3. **No Fifth Microservice for Supporting Capabilities:**
   - Notifications and Reporting operate initially as **internal modules and background workers**, eliminating unnecessary infrastructure overhead.
4. **Preserved Technology Stack & Migrations:**
   - Python 3.10+, Django 5/6, FastAPI, MySQL 8.4 (InnoDB), Django ORM migrations as the single schema authority.
5. **Transitional Shared-Database Architecture:**
   - Single MySQL database (`mediconnect`) preserved initially with exclusive logical table ownership enforced at the application service layer. Cross-service database writes are strictly disallowed.
6. **No Distributed Transactions in Booking:**
   - Doctor shifts, breaks, holidays, unavailable periods, dynamic slot generation, and atomic booking concurrency reside **strictly inside `appointment-service`**.
7. **Clinical Governance & HIPAA/GDPR Compliance:**
   - Clinical privacy invariants, immutable audit triggers, and cryptographic SHA-256 document verification remain enforced. Application logs are strictly scrubbed of patient and clinical data.

---

## 2. Target Architecture Overview

```mermaid
flowchart TD
    subgraph Clients["End Users & External Consumers"]
        Browser["Web Browser (Patients, Doctors, Receptionists, Admins)"]
        APIClient["API Consumers & Telehealth Clients"]
    end

    subgraph Azure_Network["Azure Virtual Network (VNet: 10.0.0.0/16)"]
        subgraph Ingress_Layer["Ingress & Edge Routing Layer"]
            AppGW["Azure Application Gateway / NGINX Ingress Controller\n(TLS Termination, WAF, Path-Based Routing)"]
        end

        subgraph AKS_Cluster["Azure Kubernetes Service (Cluster: mediconnect-aks | Namespace: mediconnect)"]
            FrontendPod["mediconnect-frontend\n(Django Templates - Port 8080)\nSession Auth, CSRF, Portal Views"]

            subgraph Backend_Microservices["Core Backend Microservices (FastAPI ASGI Engines)"]
                IdentitySvc["identity-service (Port 8001)\nAuth, PBKDF2, HMAC/JWT, Users, Roles"]
                PatientProviderSvc["patient-provider-service (Port 8002)\nPatients, Doctors, Departments, Specialities"]
                AppointmentSvc["appointment-service (Port 8003)\nSchedules, Slots, Concurrency Row-Locking"]
                ClinicalSvc["clinical-service (Port 8004)\nConsultations, Prescriptions, Audit, PDF"]
            end

            subgraph Supporting_Modules["Supporting Background Capabilities (Non-Independent Microservices)"]
                NotificationWorker["Supporting Notification Module / Worker\n(In-App Alerts, Event Subscriptions, Deduplication)"]
                ReportWorker["Supporting Reporting Module\n(KPI Aggregations, Daily Trends, CSV Exports)"]
            end
        end

        subgraph Managed_Azure_Data["Managed Azure Persistence & PaaS Infrastructure"]
            MySQL[("Azure Database for MySQL Flexible Server\nSingle Physical DB: mediconnect (MySQL 8.4 InnoDB)\nAuthoritative Django Schema Migrations")]
            BlobStorage[("Azure Blob Storage\nContainer: prescriptions-secure\nAES-256 Encrypted Clinical PDFs")]
            KeyVault["Azure Key Vault\n(Secrets, TLS Certs, Token Signing Keys)"]
            ServiceBus["Azure Service Bus (Optional Event Broker)\nTopics: appointment-events, clinical-events"]
            AppInsights["Azure Monitor & Application Insights\n(Structured Logs, Distributed Tracing, APM Metrics)"]
        end
    end

    Browser -->|HTTPS / Port 443| AppGW
    APIClient -->|HTTPS / Port 443| AppGW

    AppGW -->|/* (HTML UI)| FrontendPod
    AppGW -->|/api/v1/auth, /api/v1/admin/users| IdentitySvc
    AppGW -->|/api/v1/departments, /api/v1/doctors, /api/v1/patients| PatientProviderSvc
    AppGW -->|/api/v1/appointments, /api/v1/availability, /api/v1/schedules| AppointmentSvc
    AppGW -->|/api/v1/consultations, /api/v1/prescriptions| ClinicalSvc
    AppGW -->|/api/v1/notifications| NotificationWorker
    AppGW -->|/api/v1/reports| ReportWorker

    FrontendPod -->|Internal REST / HTTP (Connection Pool)| IdentitySvc
    FrontendPod -->|Internal REST / HTTP (Connection Pool)| PatientProviderSvc
    FrontendPod -->|Internal REST / HTTP (Connection Pool)| AppointmentSvc
    FrontendPod -->|Internal REST / HTTP (Connection Pool)| ClinicalSvc

    IdentitySvc -->|Exclusive Write: roles, users, user_roles| MySQL
    PatientProviderSvc -->|Exclusive Write: departments, specialities, profiles| MySQL
    AppointmentSvc -->|Exclusive Write: schedules, breaks, holidays, appointments| MySQL
    ClinicalSvc -->|Exclusive Write: consultations, prescriptions, audit_logs| MySQL
    NotificationWorker -->|Exclusive Write: notifications| MySQL

    ClinicalSvc -->|Secure PDF Archiving (SAS Signed URLs)| BlobStorage
    Backend_Microservices -.->|Domain Events (Optional)| ServiceBus
    NotificationWorker -.->|Consume Lifecycle Events| ServiceBus
    Backend_Microservices -.->|Azure Workload Identity / CSI Driver| KeyVault
    Backend_Microservices -->|Telemetry & Correlation IDs| AppInsights
```

---

## 3. Core Microservices Specification

### 3.1. Service 1: Identity Service (`identity-service`)
- **Runtime:** FastAPI (Asynchronous ASGI via Uvicorn)
- **Port:** Internal ClusterIP: 8001
- **Domain Scope:** User authentication, identity lifecycles, and authorization.
- **Responsibilities:**
  - User authentication and credential verification.
  - Token generation and validation preserving existing HMAC-SHA256 signature contracts during Phase 1–3 extraction, with a documented future migration to standard RFC 7519 JWT.
  - Backward-compatible PBKDF2-SHA256 password hashing.
  - System roles governance (`PATIENT`, `DOCTOR`, `ADMIN`, `RECEPTIONIST`).
  - Role-based access control (RBAC) validation.
  - Administrative user provisioning, updates, and non-destructive deactivation (with self-deactivation guards).
- **Owned Database Tables (3 Tables):** `users`, `roles`, `user_roles`.
- **Exclusive Write Ownership:** Only `identity-service` writes to `users`, `roles`, and `user_roles`.

### 3.2. Service 2: Patient & Provider Service (`patient-provider-service`)
- **Runtime:** FastAPI (Asynchronous ASGI via Uvicorn)
- **Port:** Internal ClusterIP: 8002
- **Domain Scope:** Patient registry, physician credentials, and hospital clinical taxonomy.
- **Responsibilities:**
  - Patient self-registration, demographics, emergency contacts, and baseline medical summary.
  - Doctor profiles, medical license validation, bio, consultation fees, and telehealth toggles.
  - Public doctor search with multi-criteria filtering (department, speciality, telehealth).
  - Clinical departments management (Cardiology, Pediatrics, etc.) and department status toggles.
  - Medical specialities management and doctor-speciality mappings.
  - Front-desk receptionist staff profiles and hospital administrator profiles.
- **Owned Database Tables (7 Tables):** `departments`, `specialities`, `patient_profiles`, `doctor_profiles`, `doctor_specialities`, `receptionist_profiles`, `admin_profiles`.
- **Exclusive Write Ownership:** Only `patient-provider-service` writes to these 7 tables.
- **Note on Notifications:** Notice that `notifications` is **not** assigned here. It is handled by the Supporting Notification Module.

### 3.3. Service 3: Appointment Service (`appointment-service`)
- **Runtime:** FastAPI (Asynchronous ASGI via Uvicorn)
- **Port:** Internal ClusterIP: 8003
- **Domain Scope:** Physician availability calendars, dynamic slot calculation, and booking engine.
- **Responsibilities:**
  - Doctor weekly recurring working shifts by weekday (0=Mon to 6=Sun) and slot duration.
  - Doctor break definitions (recurring lunch/administrative breaks).
  - Doctor declared holidays and hospital full-day closures.
  - Doctor temporary unavailable periods (surgeries, conferences).
  - Real-time conflict-free available slot calculation.
  - **Atomic appointment booking with pessimistic row-level locking (`select_for_update`)**.
  - Appointment cancellation and rescheduling workflows.
  - State machine transitions (`PENDING` -> `CONFIRMED` -> `IN_PROGRESS` -> `COMPLETED` -> `CANCELLED` -> `NO_SHOW`).
  - Operational appointment overviews for front-desk staff and hospital administrators.
- **Owned Database Tables (5 Tables):** `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`, `appointments`.
- **CRITICAL CONCURRENCY BOUNDARY:**
  - Working shifts, breaks, holidays, unavailable intervals, and booking logic reside **within this single service**.
  - **Zero distributed transactions** or two-phase commits (2PC) during booking.
  - Double-booking prevention remains guaranteed by atomic MySQL InnoDB transactions with row-level locking.

### 3.4. Service 4: Clinical Service (`clinical-service`)
- **Runtime:** FastAPI (Asynchronous ASGI via Uvicorn)
- **Port:** Internal ClusterIP: 8004
- **Domain Scope:** Medical consultations, clinical documentation, digital prescriptions, and clinical audit records.
- **Responsibilities:**
  - Consultation encounter initiation, progress, and completion.
  - Clinical documentation (chief complaint, examination notes, diagnosis, treatment plan).
  - Immutable consultation notes upon completion; auditable post-completion addenda (`ConsultationAmendment`).
  - Electronic prescription drafting, medication item validation, and atomic issuance.
  - Prescription status lifecycle (`DRAFT` -> `ISSUED` -> `CANCELLED`).
  - Tamper-evident PDF document generation with cryptographic SHA-256 checksums.
  - Secure document storage integration (Azure Blob Storage with signed URLs).
  - Append-only clinical audit logs (`clinical_audit_logs`) with tamper-resistant SQL triggers.
  - Strict clinical privacy enforcement (only treating doctor and patient owner have access to clinical notes).
- **Owned Database Tables (6 Tables):** `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs`.
- **Exclusive Write Ownership:** Only `clinical-service` writes to these 6 tables.

---

## 4. Supporting Capabilities (Internal Modules & Background Workers)

To avoid infrastructure over-engineering and service sprawl, supporting functions are not deployed as independent microservices:

### 4.1. Supporting Notification Module / Worker
- **Owned Table (1 Table):** `notifications`.
- **Execution Model:** An internal module co-hosted with `patient-provider-service` or deployed as a lightweight background worker container sharing the codebase.
- **Responsibilities:**
  - Persists in-app notifications with deterministic deduplication (`deduplication_key`).
  - Manages unread counters and read status (`is_read`, `read_at`).
  - Subscribes to lifecycle events (`AppointmentBooked`, `AppointmentCancelled`, `ConsultationCompleted`, `PrescriptionIssued`).
  - Future extension: Azure Communication Services (Email/SMS).

### 4.2. Supporting Reporting Module
- **Execution Model:** An internal module co-hosted inside `appointment-service` (where primary operational volume data resides).
- **Responsibilities:**
  - Calculates operational KPIs (cancellation rates, volume trends, doctor workloads).
  - Generates downloadable CSV exports and ReportLab executive PDF summaries.
  - Reads data from appointment tables and queries `patient-provider-service` for provider/department names via internal REST APIs.

---

## 5. Transitional Shared-Database vs. Future Database-per-Service Architecture

```
+----------------------------------------------------------------------------------------------------+
|                                    DATABASE ARCHITECTURE PHASES                                    |
+---------------------------------------------------+------------------------------------------------+
| Phase A: Transitional Shared-Database (Initial)   | Phase B: Future Database-per-Service (Target)  |
+---------------------------------------------------+------------------------------------------------+
| - Single physical MySQL 8.4 database (mediconnect)| - Separate logical schemas or database servers |
| - Physical Foreign Key constraints preserved      | - Logical references via UUIDs / BIGINT IDs    |
| - Exclusive logical write ownership per service   | - Zero physical cross-database FK constraints  |
| - Cross-service data read via Internal REST APIs  | - Cross-service data read via REST & Caches    |
| - Shared connection string / discrete DB users    | - Isolated connection strings & DB credentials |
| - Zero database downtime during service extraction| - Eventual consistency via Azure Service Bus   |
+---------------------------------------------------+------------------------------------------------+
```

### Transitional Shared-Database Rules:
1. Physical foreign keys established in migrations `0001` through `0007` are **strictly preserved**.
2. No foreign key constraints will be dropped or modified during initial extraction.
3. Microservices connect to the same MySQL database, but each service's ORM configuration is restricted to its owned tables.
4. If `appointment-service` needs patient data, it does **not** join `patient_profiles` directly; it calls `GET /api/v1/patients/{id}` on `patient-provider-service`.

---

## 6. Authentication Architecture & Evolution Plan

### 6.1. Initial Extraction Phase: Full Backward Compatibility
- **Password Hashing:** Native PBKDF2-SHA256 (`django.contrib.auth.hashers`).
- **Web Portal Sessions:** Standard Django session cookies (`sessionid`) and CSRF tokens (`csrftoken`). Existing user sessions remain 100% valid.
- **API Bearer Tokens:** URL-safe base64-encoded JSON payload signed with HMAC-SHA256 using `DJANGO_SECRET_KEY`:
  - Token format: `<b64_payload>.<b64_signature>`
  - Payload claims: `{"sub": "<user_id>", "username": "<username>", "roles": [...], "exp": <timestamp>}`
- **Verification Across All 4 Services:** A standardized, lightweight authentication validator module (`shared.security.auth_guard`) is embedded in each microservice. It independently validates the HMAC signature and expiration using `DJANGO_SECRET_KEY` in constant time (`hmac.compare_digest`), eliminating inter-service authentication bottlenecks.

### 6.2. Future JWT Migration Roadmap (Post-Extraction)
1. **Dual-Acceptance Window:** Update `auth_guard` to accept both legacy HMAC tokens and standardized RFC 7519 RS256/EdDSA JWTs signed by `identity-service`.
2. **Key Distribution:** `identity-service` publishes its public keys via an OpenID Connect compliant JWKS endpoint (`/.well-known/jwks.json`).
3. **Seamless Transition:** When clients renew credentials via `POST /api/v1/auth/token`, they receive new RS256 JWTs with refresh token rotation.
4. **Deprecation:** Once all legacy tokens expire (24-hour TTL), HMAC verification is phased out without logging out active users.

---

## 7. Appointment Concurrency & Database Locking Mechanics

```
Client 1 (Book Slot) ──> [appointment-service] ──> BEGIN TRANSACTION (InnoDB)
                                                  │
                                                  ├──> SELECT * FROM doctor_profiles 
                                                  │    WHERE id = 42 FOR UPDATE;  <-- ROW LOCK ACQUIRED
                                                  │
Client 2 (Concurrent) ─> [appointment-service] ──> BEGIN TRANSACTION (InnoDB)
                                                  │
                                                  ├──> SELECT * FROM doctor_profiles 
                                                  │    WHERE id = 42 FOR UPDATE;  <-- WAITS FOR LOCK
                                                  │
Client 1                                          ├──> Validate shifts, breaks, holidays
                                                  ├──> Check overlapping bookings (COUNT=0)
                                                  ├──> INSERT INTO appointments (...)
                                                  └──> COMMIT TRANSACTION;  <-- LOCK RELEASED
                                                  
Client 2                                          ├──> LOCK ACQUIRED
                                                  ├──> Check overlapping bookings (COUNT=1)
                                                  ├──> ROLLBACK TRANSACTION;
                                                  └──> Raise AppointmentConflictError (HTTP 409)
```

### Concurrency Rules Preserved:
1. **Transaction Isolation:** MySQL InnoDB `REPEATABLE READ` (default) or `READ COMMITTED`.
2. **Pessimistic Row Locking:** `DoctorProfile.objects.select_for_update().filter(id=doctor_id, is_active=True).first()` serializes all concurrent bookings for that physician.
3. **Atomic Boundary:** The doctor lock, shift validation, break checking, holiday verification, overlap query, and appointment insertion happen in a single local database transaction (`transaction.atomic()`).
4. **Zero Cross-Service Transactions:** No distributed locks, two-phase commits (2PC), or Saga orchestrations are introduced into appointment booking.

---

## 8. Clinical Data Security, Storage & Observability

### 8.1. Clinical Audit Integrity
- `clinical_audit_logs` remains strictly append-only.
- Protected by both application-level model guards (`PermissionError` in `save()` and `delete()`) and MySQL engine triggers (`trg_clinical_audit_no_update`, `trg_clinical_audit_no_delete`).

### 8.2. Secure Prescription Document Migration (Local Filesystem -> Azure Blob Storage)
- **Phase 1-3:** PDFs generated via ReportLab are written to local protected filesystem (`storage/prescriptions/`).
- **Phase 5 (Azure Deployment):**
  1. An Azure Blob Storage adapter (`AzureBlobDocumentService`) is integrated into `clinical-service`.
  2. PDFs are uploaded directly to the private container `prescriptions-secure` with AES-256 server-side encryption.
  3. The database record `prescription_documents` retains the document UUID, blob path, and SHA-256 checksum.
  4. On document download, `clinical-service` checks user authorization (assigned doctor or patient owner), verifies the SHA-256 checksum, and generates a time-limited Shared Access Signature (SAS) URL (15-minute validity) or streams the binary payload.

### 8.3. Sensitive Data Scrubbing in Logs (HIPAA / GDPR)
- Application loggers across all four services and frontend must **never log**:
  - Passwords or token credentials.
  - Patient names, contact info, or dates of birth.
  - Clinical examination notes, diagnoses, or medication item names.
- Log format standard:
  ```json
  {
    "timestamp": "2026-11-23T11:45:00Z",
    "level": "INFO",
    "service": "clinical-service",
    "trace_id": "c7a8b9-4d2e-4f1a-8b1c",
    "actor_id": 104,
    "actor_role": "DOCTOR",
    "action": "PRESCRIPTION_ISSUE",
    "resource_id": "RX-20261123-A8F1",
    "status": "SUCCESS"
  }
  ```

---

## 9. Risk Register

| Risk ID | Risk Description | Likelihood | Impact | Mitigation Strategy | Contingency Plan |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **RSK-01** | **Appointment Double-Booking Regression** during service extraction | Low | High | Keep all booking, shifts, breaks, holidays, and row-locking logic in `appointment-service`. Run concurrent booking stress tests (50 concurrent threads) before approval. | Rollback to monolithic booking logic; maintain single transaction boundary. |
| **RSK-02** | **Session Invalidation** during frontend extraction | Medium | High | Retain Django session cookies and HMAC token signing algorithms unchanged. Shared auth validator deployed across all 4 services. | Retain monolithic session backend in Django frontend until token migration is verified. |
| **RSK-03** | **Cascading Service Latency** from synchronous inter-service REST calls | Medium | Medium | Implement strict 3-second HTTP timeouts, connection pooling, and circuit breaking via Tenacity/httpx. | Cache non-sensitive taxonomy and doctor profile metadata in-memory for 5 minutes. |
| **RSK-04** | **Clinical Data Leakage** in application logs | Low | Critical | Implement automated structured logging filter that redacts sensitive clinical fields (`notes`, `diagnosis`, `medications`). | Periodic automated log scans and audit log verification. |
| **RSK-05** | **Prescription PDF Checksum Mismatch** during Azure Blob Storage migration | Low | High | Pre-migration script verifies SHA-256 of all files in `storage/prescriptions/` against `prescription_documents`. | Dual-storage fallback: check Azure Blob Storage first, fall back to local disk if blob is missing. |
| **RSK-06** | **Database Lock Contention** on `DoctorProfile` during peak booking hours | Low | Medium | Lock duration is minimized (under 15ms) by keeping all non-database validation outside the transaction and executing only fast index queries inside. | Optimize MySQL InnoDB buffer pool and transaction isolation settings. |

---

## 10. Service Extraction Dependency Order

The extraction of microservices must follow a strict topological order based on domain dependency hierarchy:

```
Step 1: identity-service (Foundation)
   │
   ▼
Step 2: patient-provider-service (Requires User IDs for Profiles)
   │
   ▼
Step 3: appointment-service (Requires Doctor & Patient Profiles for Bookings)
   │
   ▼
Step 4: clinical-service (Requires Appointments for Consultations & Prescriptions)
   │
   ▼
Step 5: mediconnect-frontend (Refactored to Consume Services 1–4 via REST)
   │
   ▼
Step 6: Supporting Modules & Azure Integration (Notifications, Reports, Blob Storage)
```

1. **`identity-service` (First):** Foundational service. All other domains depend on `user_id` and token verification contracts.
2. **`patient-provider-service` (Second):** Depends on `users`. Establishes patient and doctor profiles, departments, and specialities needed by scheduling and clinical encounters.
3. **`appointment-service` (Third):** Depends on `DoctorProfile` and `PatientProfile` IDs. Encapsulates slot generation and atomic booking.
4. **`clinical-service` (Fourth):** Depends on `Appointment` IDs to initiate clinical consultations and issue prescriptions.
5. **`mediconnect-frontend` (Fifth):** Once backend microservice REST endpoints are verified with automated unit tests, frontend views are refactored from direct Python service calls to HTTP client API calls.
6. **Supporting Capabilities (Final):** Notification module event wiring and reporting aggregations connected across the verified services.
