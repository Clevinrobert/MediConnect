# MediConnect — Phase 6A: Clinical Service Extraction Blueprint

**Document Reference:** `docs/architecture/CLINICAL_SERVICE_EXTRACTION_PLAN.md`  
**Date:** November 23, 2026  
**Status:** **PLANNING COMPLETE (READ-ONLY INSPECTION)**  
**Target Migration Phase:** Phase 6B (Clinical Service Implementation)  
**Author:** Lead Backend Architect & Microservices Specialist  

---

## 1. Executive Overview

This plan defines the architecture, folder structure, service boundaries, database ownership, appointment integration strategy, document storage abstraction, and step-by-step implementation sequence for extracting the **Clinical Service** into a standalone FastAPI microservice operating on **Port 8004**.

Following the successful extractions of Identity Service (Port 8001), Patient & Provider Service (Port 8002), and Appointment Service (Port 8003), the Clinical Service represents the fourth core domain microservice of MediConnect.

---

## 2. Service Boundary & Architecture Blueprint

```
+-----------------------------------------------------------------------------------+
|                           CLINICAL SERVICE (PORT 8004)                            |
+-----------------------------------------------------------------------------------+
|  FastAPI Application Framework (Python 3.14+, SQLAlchemy 2.0 Async/Sync, Pydantic) |
|                                                                                   |
|  ROUTER ARCHITECTURE:                                                             |
|  - /api/v1/consultations      (start, draft, complete, amendments)                |
|  - /api/v1/prescriptions      (list, create, update, issue, cancel, download)     |
|  - /api/v1/patient-history    (patient completed clinical encounters & history)   |
|  - /api/v1/clinical-audit     (administrative append-only audit inspections)      |
|  - /health & /ready           (liveness & database readiness probes)              |
|                                                                                   |
|  AUTHORITATIVE TABLE OWNERSHIP:                                                   |
|  1. consultations                                                                 |
|  2. consultation_amendments                                                       |
|  3. prescriptions                                                                 |
|  4. prescription_items                                                            |
|  5. prescription_documents                                                        |
|  6. clinical_audit_logs                                                           |
|                                                                                   |
|  READ-ONLY CROSS-SERVICE REFERENCES (Transitional Shared MySQL):                   |
|  - appointments               (Appointment Service - Port 8003)                   |
|  - patient_profiles           (Patient & Provider Service - Port 8002)            |
|  - doctor_profiles            (Patient & Provider Service - Port 8002)            |
|  - users                      (Identity Service - Port 8001)                      |
|                                                                                   |
|  DOCUMENT ENGINE:                                                                 |
|  - ReportLab PDF Generation Engine                                                |
|  - Cryptographic SHA-256 Checksum Engine                                          |
|  - Atomic Filesystem Writer & Secure Streamer                                     |
+-----------------------------------------------------------------------------------+
```

---

## 3. Target Directory & Package Structure

The extracted service will be located at `services/clinical-service/`:

```
services/clinical-service/
├── .dockerignore
├── .env.example
├── Dockerfile
├── requirements.txt
├── README.md
├── API_MAPPING.md
├── DATABASE_OWNERSHIP.md
├── SECURITY.md
├── TEST_REPORT.md
├── src/
│   ├── __init__.py
│   ├── main.py                     # FastAPI entrypoint, router mounts, middleware
│   ├── config.py                   # Pydantic BaseSettings, dual-convention env loading
│   ├── database.py                 # SQLAlchemy engine, SessionLocal, Base
│   ├── models.py                   # SQLAlchemy 2.0 models for 6 owned tables
│   ├── schemas.py                  # Pydantic v2 validation & response schemas
│   ├── security.py                 # JWT decoding, get_current_user, role-check dependencies
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py         # DB session, auth, IP extraction dependencies
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py           # V1 aggregated API router
│   │       ├── consultations.py    # /consultations endpoints
│   │       ├── prescriptions.py    # /prescriptions endpoints
│   │       ├── patient_history.py  # /patient-history endpoints
│   │       └── clinical_audit.py   # /clinical-audit endpoints
│   └── services/
│       ├── __init__.py
│       ├── consultation_service.py # Encounter lifecycle & amendments
│       ├── prescription_service.py # Electronic prescription lifecycle
│       ├── document_service.py     # ReportLab PDF rendering & SHA-256 validation
│       └── audit_service.py        # Append-only audit logger with clinical redaction
└── tests/
    ├── __init__.py
    ├── conftest.py                 # Test fixtures, SQLite in-memory, mock JWTs
    ├── test_health.py              # /health and /ready probes
    ├── test_consultations.py       # Start, draft, complete, amendment workflows
    ├── test_prescriptions.py       # Draft, item validation, issue, cancel
    ├── test_document_generation.py # ReportLab PDF, checksum verification, atomic writes
    ├── test_patient_history.py     # Completed encounters, draft masking, patient isolation
    ├── test_rbac_security.py       # Role boundaries, receptionist/admin blocking
    └── test_clinical_audit.py      # Append-only integrity, trigger testing
```

---

## 4. Appointment Service Integration Strategy

### 4.1 The Coupling Challenge
In the monolith, consultations and appointments are tightly coupled:
1. `consultations.appointment_id` is a 1:1 foreign key to `appointments.id`.
2. `ConsultationService.start_consultation` validates that `appointment.status != 'CANCELLED'`, verifies `appointment.doctor_id == current_doctor_id`, and sets `appointment.status = 'IN_PROGRESS'`.
3. `ConsultationService.complete_consultation` sets `appointment.status = 'COMPLETED'` in the same atomic database transaction.

### 4.2 Decoupling Strategy & Internal API Contract

#### Service Ownership Boundary:
- **Clinical Service** owns clinical records: `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs`.
- **Appointment Service** owns scheduling and appointments: `appointments`, `doctor_schedules`, `doctor_breaks`, `doctor_holidays`, `doctor_unavailable_periods`.
- **Strict Invariant:** Clinical Service must **never** directly write to or update the `appointments` table under any circumstance—not in transitional shared-database mode and not in target database-per-service mode.

#### Appointment Service Endpoint Analysis:
- Existing `PATCH /api/v1/admin/appointments/{appointment_id}/status`: Admin-only, requires `RoleEnum.ADMIN` JWT, but strictly forbids transitions to `IN_PROGRESS` or `COMPLETED` (`BookingService.admin_update_status` explicitly raises `ValueError: Administrative transition to '{new_status}' is strictly forbidden. Only the attending doctor can initiate or complete a clinical consultation.`).
- Existing `POST /api/v1/appointments/{id}/cancel` and `/reschedule`: Handle cancellation and rescheduling only.
- **Defect Identified:** Appointment Service currently has **NO** endpoint that allows transitioning an appointment to `IN_PROGRESS` or `COMPLETED`.

#### Proposed Internal API Contract on Appointment Service:
- **Route:** `POST /api/v1/internal/appointments/{appointment_id}/clinical-status`
- **Authentication:** Service-to-service internal authentication via `X-Internal-Service-Key: <SECRET>` header (matching `INTERNAL_SERVICE_KEY`), rejecting untrusted calls with `401 Unauthorized` / `403 Forbidden`. End-user or browser access is strictly prohibited.
- **Request Body:**
  ```json
  {
    "status": "IN_PROGRESS" | "COMPLETED",
    "consultation_id": 42,
    "doctor_id": 15
  }
  ```
- **State Machine Validation in Appointment Service:**
  - Transition to `IN_PROGRESS`: Permitted only from `CONFIRMED` (or already `IN_PROGRESS` for idempotency). Requires `appointment.doctor_id == doctor_id`.
  - Transition to `COMPLETED`: Permitted only from `IN_PROGRESS` (or already `COMPLETED` for idempotency). Requires `appointment.doctor_id == doctor_id`.
  - If appointment is `CANCELLED`: Rejects with `409 Conflict`.
  - If doctor ID does not match: Rejects with `403 Forbidden`.
- **Response Schema (`200 OK`):**
  ```json
  {
    "appointment_id": 101,
    "status": "IN_PROGRESS",
    "consultation_id": 42,
    "doctor_id": 15,
    "updated_at": "2026-11-23T14:00:00Z"
  }
  ```

#### Failure Handling & Resilience Strategy:
1. **Encounter Creation (`IN_PROGRESS`) Failure Handling:**
   - If local `Consultation` creation succeeds with `status = 'IN_PROGRESS'`, but the HTTP call to Appointment Service fails or times out:
     - Consultation is safely committed in Clinical Service.
     - Appointment remains in `CONFIRMED` in Appointment Service.
     - **Idempotent Retry:** Doctor retries starting consultation. Because `consultations.appointment_id` is unique (`uq_consultation_appointment`), `ConsultationService.start_consultation` finds the existing record and retries the internal status update to Appointment Service.
     - Clinical Service writes a pending task to an internal outbox table `clinical_outbox_events`.
2. **Encounter Completion (`COMPLETED`) Failure Handling:**
   - If local `Consultation` completion succeeds with `status = 'COMPLETED'`, but the HTTP call to Appointment Service fails or times out:
     - Consultation is safely locked and immutable in Clinical Service.
     - Appointment remains in `IN_PROGRESS` in Appointment Service.
     - **Idempotent Retry:** Any subsequent call to complete consultation returns the existing completed record and retries the status update.
     - Outbox event `{event_type: "APPOINTMENT_STATUS_SYNC", appointment_id: 101, target_status: "COMPLETED"}` is enqueued.
3. **Timeouts, Retry Limits & Circuit Breaking:**
   - Outgoing HTTP client: Connect timeout `1.0s`, read timeout `2.0s`.
   - Max 3 retries with exponential backoff (`0.2s`, `0.5s`, `1.0s`) on transient network/5xx errors.
   - If all retries fail or Appointment Service is unavailable (503 / connection refused):
     - Clinical encounter operation succeeds locally; status sync is recorded in `clinical_outbox_events` (`status = 'PENDING'`).
     - Clinical workflow is never blocked or aborted due to scheduling service unavailability.
4. **Reconciliation Worker:**
   - Background worker runs every 5 minutes in Clinical Service.
   - Scans `clinical_outbox_events` with `status = 'PENDING'`, re-delivering status updates to Appointment Service.
   - Once acknowledged with `200 OK`, event is marked `'DELIVERED'`.
5. **Transitional Shared-MySQL vs. Target DB-per-Service:**
   - **Transitional Shared-MySQL (Phase 6):**
     - Services share the MySQL host, but table boundaries are strictly respected: Clinical Service interacts with `appointments` exclusively via Appointment Service's internal HTTP API.
     - `clinical_outbox_events` is stored in the shared database under Clinical Service domain.
   - **Target DB-per-Service (Phase 7):**
     - Complete physical database separation.
     - Foreign key `consultations.appointment_id` is purely logical (`BIGINT` without physical constraint).
     - Outbox table is drained by an event publisher emitting `ConsultationStartedEvent` and `ConsultationCompletedEvent` onto an asynchronous message broker (RabbitMQ/Kafka) consumed by Appointment Service.

---

## 5. Document Storage Abstraction Strategy

### 5.1 Monolith Storage Analysis
The monolith stores prescription documents on the local filesystem:
- Root directory: `MEDICONNECT_DOCUMENT_ROOT` (defaults to `<PROJECT_ROOT>/protected_documents/prescriptions/`).
- File hierarchy: `<MEDICONNECT_DOCUMENT_ROOT>/YYYY/MM/<document_uuid>.pdf`.
- Temporary file for atomic write: `<document_uuid>.tmp.<random_hex>`.
- Cryptographic validation: SHA-256 hash calculated from disk and stored in `prescription_documents.file_checksum_sha256`.
- Access: Streamed via Django/FastAPI `FileResponse` with `Cache-Control: private, no-store`.

### 5.2 Microservice Storage Architecture
1. **Local Filesystem Driver (Phase 6):**
   - Retain identical folder hierarchy and atomic write mechanism (`tempfile` $\rightarrow$ `os.replace`).
   - Configure `MEDICONNECT_DOCUMENT_ROOT` via environment variable.
   - Map a shared Docker volume or host directory so existing generated PDFs remain accessible.
2. **Storage Provider Abstraction (Future Cloud Readiness):**
   - Create a clean `StorageBackend` interface:
     ```python
     class StorageBackend(ABC):
         @abstractmethod
         def save_file(self, relative_path: str, data: bytes) -> Tuple[int, str]: ...
         @abstractmethod
         def get_file_stream(self, relative_path: str) -> BinaryIO: ...
         @abstractmethod
         def verify_integrity(self, relative_path: str, expected_sha256: str) -> bool: ...
     ```
   - In Phase 6, provide `LocalFilesystemStorageBackend`. In Phase 7, provide `S3StorageBackend` / `AzureBlobStorageBackend`.

---

## 6. Phased Implementation Sequence for Phase 6B

```
+---------------------------------------------------------------------------------------+
|                            PHASE 6B IMPLEMENTATION STEPS                              |
+---------------------------------------------------------------------------------------+
|  Step 1: Git Branch Initialization                                                    |
|          Branch `feature/clinical-service` from `feature/appointment-service`.        |
|                                                                                       |
|  Step 2: Service Scaffolding & Dependencies                                           |
|          Create `services/clinical-service/` skeleton, requirements.txt, Dockerfile.  |
|          Dependencies: FastAPI, Uvicorn, SQLAlchemy, PyMySQL, ReportLab, Pydantic.    |
|                                                                                       |
|  Step 3: Database Models & Schema Parity                                              |
|          Implement SQLAlchemy 2.0 models for all 6 tables with 100% parity.           |
|                                                                                       |
|  Step 4: Core Domain Services                                                         |
|          Extract `ConsultationService`, `PrescriptionService`,                        |
|          `PrescriptionDocumentService`, and `ClinicalAuditService`.                   |
|                                                                                       |
|  Step 5: API Routers & Request Validation                                             |
|          Mount consultations, prescriptions, history, and audit routers.              |
|                                                                                       |
|  Step 6: Security, RBAC & Privacy Masking                                             |
|          Implement JWT auth, role dependencies, receptionist/admin blocking,          |
|          confidential clinical content redaction in audit logs.                       |
|                                                                                       |
|  Step 7: Comprehensive Test Suite Implementation                                      |
|          Develop full unit, API, document generation, and RBAC test suite.            |
|                                                                                       |
|  Step 8: Verification & Regression Gate                                               |
|          Run Clinical Service suite, then run regression suites for Identity,         |
|          Patient & Provider, and Appointment services.                                |
+---------------------------------------------------------------------------------------+
```

---

## 7. Migration & Rollback Safety Rules

1. **Zero Monolith Edits:** The original monolith source and migration history must remain completely untouched.
2. **Zero Modification to Extracted Services:** Identity Service (8001), Patient & Provider Service (8002), and Appointment Service (8003) must receive zero changes.
3. **Database Schema Non-Destruction:** No tables may be dropped, renamed, or recreated. All foreign keys and database triggers must be preserved.
4. **Prescription Document Safety:** Existing files in `protected_documents/prescriptions/` must never be deleted, overwritten, or moved.

