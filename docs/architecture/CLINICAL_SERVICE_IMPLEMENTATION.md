# MediConnect — Phase 6 Clinical Service Implementation Specification

**Document Version:** 1.0.0  
**Phase:** 6  
**Service:** Clinical Service  
**Port:** 8004  
**Framework:** FastAPI 0.115+ / Starlette  
**ORM:** SQLAlchemy 2.0 (Strict Parity)  
**Target Database:** MySQL 8.4 (Shared Physical Database, Bounded Microservice Context)  
**Git Branch:** `feature/clinical-service`  
**Base Commit:** `655878e2b4c3e4d3e1847642b0a1293df474b127`

---

## 1. Executive Summary

Phase 6 completes the extraction of the MediConnect Clinical Encounter subsystem into an autonomous, high-performance microservice running on port `8004`. The Clinical Service is responsible for:
- Medical consultations lifecycle (`IN_PROGRESS` $\rightarrow$ `COMPLETED`).
- Clinical notes auto-saving and draft persistence.
- Tamper-evident consultation amendments with historical change tracking.
- Electronic prescriptions lifecycle (`DRAFT` $\rightarrow$ `ISSUED` $\rightarrow$ `CANCELLED`).
- Production-grade ReportLab PDF generation with cryptographic SHA-256 integrity verification.
- Patient medical encounter history retrieval with role-based clinical privacy boundaries.
- Append-only clinical audit logging with confidential clinical detail masking.

The service strictly owns exactly six database tables, preserves byte-for-byte schema compatibility with Django migration `0004_add_clinical_consultations_prescriptions_audit` and `0005_enforce_clinical_audit_immutability`, and introduces zero database schema changes or migrations at runtime.

---

## 2. Directory Structure and Architectural Layout

The service is isolated under `services/clinical-service/`:

```
services/clinical-service/
├── Dockerfile                      # Non-root multi-stage container specification (UID 10001)
├── README.md                       # Service deployment and operations guide
├── requirements.txt                # Pinned production and test dependencies
├── .env.example                    # Dual database variable template
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI application entrypoint with lifespan manager
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py         # DB session, principal extractor, require_role factory
│   │   ├── health.py               # /health, /ready, / probes
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py           # V1 endpoint aggregator
│   │       ├── consultations.py    # Encounters, draft notes, amendments
│   │       ├── prescriptions.py    # Electronic Rx drafting, items, issuance, cancel
│   │       ├── patient_history.py  # Patient medical history with role privacy
│   │       ├── documents.py        # ReportLab PDF generation, streaming, verify
│   │       └── audit.py            # Administrative compliance log queries
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py               # Pydantic v2 Settings (dual DB_* / MYSQL_* support)
│   │   ├── logging.py              # Structured ISO-8601 logging
│   │   └── security.py             # HMAC-SHA256 TokenVerifier and Principal models
│   ├── db/
│   │   ├── __init__.py
│   │   └── session.py              # SQLAlchemy 2.0 engine, pooling, safe health probes
│   ├── models/
│   │   ├── __init__.py
│   │   ├── consultation.py         # Consultation, ConsultationAmendment
│   │   ├── prescription.py         # Prescription, PrescriptionItem, PrescriptionDocument
│   │   ├── audit.py                # ClinicalAuditLog with append-only event listeners
│   │   └── external.py             # Read-only auxiliary views (User, DoctorProfile, PatientProfile, Appointment)
│   ├── repositories/
│   │   ├── __init__.py
│   │   ├── consultation_repository.py
│   │   ├── prescription_repository.py
│   │   ├── document_repository.py
│   │   └── audit_repository.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── consultation.py         # Request/Response Pydantic schemas
│   │   ├── prescription.py
│   │   ├── patient_history.py
│   │   ├── document.py
│   │   ├── audit.py
│   │   └── health.py
│   └── services/
│       ├── __init__.py
│       ├── consultation_service.py # Encounter lifecycles, draft updates, amendments
│       ├── prescription_service.py # Rx drafting, line items validation, issuance
│       ├── prescription_document_service.py # ReportLab PDF generator, atomic writer, SHA-256
│       ├── clinical_audit_service.py # Sensitive metadata sanitization & append-only log
│       └── appointment_client.py   # Machine-to-machine HTTP client for port 8003
└── tests/
    ├── __init__.py
    ├── conftest.py                 # SQLite in-memory static pool fixture & seed harness
    ├── test_config.py              # Configuration & dual environment variable support
    ├── test_database.py            # Session lifecycles & schema creation prevention
    ├── test_health.py              # Probe endpoints and database readiness
    ├── test_identity_interop.py    # Identity Service HMAC-SHA256 token verification
    ├── test_security.py            # Token validation, tampering, expiration, malformed
    ├── test_models_schema.py       # Strict schema parity and MySQL DDL compilation
    ├── test_consultations.py       # Encounter lifecycles, draft notes, amendments, privacy
    ├── test_prescriptions.py       # Rx lifecycle, line item validation, immutability, cancel
    ├── test_documents.py           # ReportLab PDF, SHA-256 integrity, path traversal, verify
    ├── test_appointment_integration.py # Internal API sync, retry backoff, graceful fallback
    └── test_audit.py               # Sensitive metadata sanitization, append-only, admin RBAC
```

---

## 3. Database Ownership and Schema Parity

The Clinical Service exclusively owns exactly six tables:

| Table Name | Entity Purpose | Authoritative Migration Origin |
| :--- | :--- | :--- |
| `consultations` | Medical encounter record tied 1:1 to an appointment | `0004` (core) |
| `consultation_amendments` | Immutable addenda/corrections to completed consultations | `0004` (core) |
| `prescriptions` | Electronic prescription header tied to consultation | `0004` (core) |
| `prescription_items` | Individual prescribed medications, dosages, and instructions | `0004` (core) |
| `prescription_documents` | File metadata, storage path, and SHA-256 cryptographic hashes | `0004` (core) |
| `clinical_audit_logs` | Immutable audit trail for all clinical domain actions | `0004` & `0005` (core) |

### 3.1 Strict Safety Invariants
- `Base.metadata.create_all()` is **strictly prohibited** at service startup.
- No DDL migrations or schema alterations are executed.
- `clinical_outbox_events` is deferred and not registered in `Base.metadata` to guarantee zero unapproved tables exist in the shared MySQL database.

### 3.2 Dual Database Variable Resolution
The configuration layer resolves database connection variables dynamically:
1. `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (Primary)
2. `MYSQL_HOST`, `MYSQL_TCP_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` (Fallback)
3. `USE_SQLITE_FALLBACK=True` with `SQLITE_DB_PATH=:memory:` (Isolated Unit Testing)

---

## 4. Architectural Patterns and Design Highlights

### 4.1 Layered Architecture
- **API Controllers (`app/api/v1/`):** Validate incoming HTTP payloads using Pydantic schemas, extract authenticated principals, enforce preliminary role checks, and handle HTTP status code mapping.
- **Service Layer (`app/services/`):** Implements all clinical business logic, status transitions, doctor authorization checks, cross-service synchronization, and audit logging.
- **Repository Layer (`app/repositories/`):** Executes SQLAlchemy 2.0 select statements with explicit `joinedload` and `selectinload` options to prevent $N+1$ query overhead.
- **Data Models (`app/models/`):** Pure declarative SQLAlchemy 2.0 models reflecting exact column constraints, nullability, unique keys, and composite indexes.

### 4.2 Document Generation and Cryptographic Integrity
The `PrescriptionDocumentService` implements a zero-trust electronic document pipeline:
1. **ReportLab A4 Standard Layout:** Renders official prescription document with hospital header, doctor license, patient demographics, and formatted medication line item tables.
2. **Two-Pass `NumberedCanvas`:** Draws dynamic running headers and footers with total page counts ("Page X of Y"), document UUID, prescription identifier, and tamper-evident notice.
3. **Atomic File Creation:** Documents are rendered to a secure temporary file (`tempfile.NamedTemporaryFile`) on the same filesystem and atomically moved into place via `os.replace` to prevent partial reads by concurrent downloaders.
4. **SHA-256 Checksum Calculation:** File bytes are hashed immediately upon rendering and recorded in `prescription_documents.file_checksum_sha256`.
5. **Path Traversal Defense:** `resolve_safe_path` validates that all relative file paths reside strictly within `MEDICONNECT_DOCUMENT_ROOT` (defaults to `protected_documents/prescriptions/`), rejecting any `..` or absolute path escapes.
6. **Active Tamper Detection:** The download and verify endpoints read physical file bytes and recalculate the SHA-256 hash. If bytes have been modified or corrupted on disk, access is blocked and the incident is recorded in `clinical_audit_logs`.

### 4.3 Clinical Audit Logging and Sanitization
Clinical audit logging implements defense-in-depth confidentiality:
- **Masking:** Any metadata key containing `note`, `notes`, `diagnosis`, `examination`, `complaint`, `treatment`, `medicine`, `instructions`, `clinical_notes`, `symptom`, `symptoms`, or `prescription_notes` is automatically replaced with `[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]`.
- **Append-Only Immutability:** SQLAlchemy ORM event listeners (`before_update`, `before_delete`) attached to `ClinicalAuditLog` raise `PermissionError` if an update or delete is attempted in application code, reinforcing database triggers (`trg_clinical_audit_no_update`, `trg_clinical_audit_no_delete`).
- **No Foreign Keys:** In accordance with migration `0004`, `actor_id` and `patient_id` on `clinical_audit_logs` are raw `BigInteger` columns without foreign key constraints to prevent cascaded data corruption upon user deletion.

---

## 5. Security and RBAC Matrix

Authentication uses Identity Service HMAC-SHA256 tokens (`<b64_payload>.<b64_sig>`) signed with `DJANGO_SECRET_KEY`.

| Role | Consultations Start/Edit | Consultations Complete/Amend | Prescriptions Create/Issue | Prescriptions Download | Patient Medical History | Audit Logs |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DOCTOR** | Allowed (Assigned Only) | Allowed (Treating Doctor) | Allowed (Treating Doctor) | Allowed (Treating Doctor) | Allowed (Treated Patients) | Denied (403) |
| **PATIENT** | Denied (403) | Denied (403) | Denied (403) | Allowed (Own Rx Only) | Allowed (Own History Only) | Denied (403) |
| **RECEPTIONIST** | Denied (403) | Denied (403) | Denied (403) | Denied (403) | Denied (403) | Denied (403) |
| **ADMIN** | Denied (403) | Denied (403) | Denied (403) | Allowed (Compliance) | Denied (403) | Allowed (200) |

---

## 6. Containerization and Non-Root Execution

The Clinical Service Dockerfile incorporates multi-stage builds:
- **Build Stage:** Installs compiler build tools, resolves requirements into wheels.
- **Runtime Stage:** Slim Python 3.12/3.14 base image.
- **Security Context:** Creates unprivileged non-root user `appuser` with UID `10001` and GID `10001`.
- **Protected Storage:** Document directory permissions restricted to UID `10001`.

