# MediConnect Clinical Service

## 1. Service Purpose
The **Clinical Service** is an independent FastAPI microservice responsible for clinical encounters, consultation notes, clinical amendments, electronic prescriptions, prescription PDF documents, and tamper-evident clinical audit logging in the MediConnect platform.

- **Primary Port:** `8004`
- **Current Phase:** Phase 6B.1 (Foundation and Service Initialization)
- **Base Branch:** `feature/appointment-service`
- **Active Branch:** `feature/clinical-service`

---

## 2. Technology Stack
- **Web Framework:** FastAPI (`>=0.115.0`) with Starlette
- **ASGI Server:** Uvicorn (`>=0.30.0`)
- **ORM / Database Engine:** SQLAlchemy 2.0 (`>=2.0.30`) with PyMySQL (`>=1.1.0`)
- **Data Validation & Settings:** Pydantic v2 (`>=2.8.0`) and Pydantic-Settings (`>=2.4.0`)
- **Cryptography:** Python standard library `hmac`, `hashlib`, `secrets`, and `cryptography`
- **Testing Framework:** Pytest (`>=8.2.0`), HTTPX (`>=0.27.0`), FastAPI `TestClient`
- **Containerization:** Multi-stage Dockerfile (`python:3.11-slim`), non-root execution (`UID 10001`)

---

## 3. Directory Structure
```text
services/clinical-service/
├── app/
│   ├── __init__.py
│   ├── main.py                     # Application entry point, lifespan, CORS, and root endpoints
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py               # Pydantic Settings, environment variables, connection URLs
│   │   ├── logging.py              # Structured logging configuration
│   │   └── security.py             # Identity Service token verification (HMAC-SHA256) and principal models
│   ├── api/
│   │   ├── __init__.py
│   │   └── health.py               # Kubernetes-compatible /health and /ready diagnostic probes
│   ├── db/
│   │   ├── __init__.py
│   │   └── session.py              # SQLAlchemy 2.0 engine, SessionLocal, get_db, safe health checks
│   ├── models/
│   │   ├── __init__.py             # Exports all 6 core domain models and auxiliary references
│   │   ├── consultation.py         # Consultation, ConsultationAmendment, ConsultationStatusEnum
│   │   ├── prescription.py         # Prescription, PrescriptionItem, PrescriptionDocument, PrescriptionStatusEnum
│   │   ├── audit.py                # ClinicalAuditLog with append-only event listeners and action enum
│   │   └── external.py             # Read-only auxiliary models (User, PatientProfile, DoctorProfile, Appointment)
│   └── schemas/
│       ├── __init__.py
│       └── health.py               # HealthResponse and ReadinessResponse schemas
├── tests/
│   ├── __init__.py
│   ├── conftest.py                 # Pytest test client fixture, mock tokens, isolated environment
│   ├── test_health.py              # Tests for /health, /ready, and root metadata
│   ├── test_config.py              # Tests for configuration defaults, dual DB variables, CORS parsing
│   ├── test_database.py            # Tests for connection lifecycle, error sanitization, no schema auto-creation
│   ├── test_security.py            # Tests for Identity Service token validation and role checks
│   ├── test_models_schema.py       # Metadata inspection, MySQL DDL compilation, constraints, parity tests
│   └── test_identity_interop.py    # Cross-service verification with genuine Identity Service token issuer
├── .env.example                    # Template environment file
├── .gitignore                      # Git exclusion rules
├── Dockerfile                      # Production-ready multi-stage non-root Dockerfile
├── requirements.txt                # Pinned service dependencies
└── README.md                       # Comprehensive service documentation
```

---

## 4. Database Schema Ownership & Domain Models (Phase 6B.2)

### 4.1 Six Authoritative Clinical Tables
Clinical Service authoritatively owns the following six tables in the shared MySQL database:

| Table Name | SQLAlchemy Model | Purpose & Cardinality |
| :--- | :--- | :--- |
| `consultations` | `Consultation` | Clinical encounter records. 1:1 with `appointments` (`UNIQUE KEY appointment_id`). |
| `consultation_amendments` | `ConsultationAmendment` | Immutable addenda to completed consultations (`amendments` relationship). |
| `prescriptions` | `Prescription` | Electronic prescriptions (`DRAFT` $\rightarrow$ `ISSUED` $\rightarrow$ `CANCELLED`). |
| `prescription_items` | `PrescriptionItem` | Individual medication dosage, frequency, route, and duration items. |
| `prescription_documents` | `PrescriptionDocument` | Generated PDF metadata and SHA-256 checksum tracking. 1:1 with `prescriptions`. |
| `clinical_audit_logs` | `ClinicalAuditLog` | Append-only clinical audit entries with `actor_id` and `patient_id` logical IDs. |

### 4.2 Cross-Service External References
The clinical schema references records owned by other services:
- `appointments` (owned by Appointment Service)
- `doctor_profiles` (owned by Patient & Provider Service)
- `patient_profiles` (owned by Patient & Provider Service)
- `users` (owned by Identity Service)

To preserve foreign key navigation and relationship joins in the shared database without duplicating table ownership or causing metadata conflicts, read-only auxiliary models (`Appointment`, `DoctorProfile`, `PatientProfile`, `User`) are mapped under `app.models.external`.

### 4.3 Append-Only Audit Behavior
`ClinicalAuditLog` preserves two critical database and application invariants:
1. **No Physical Foreign Keys:** `actor_id` and `patient_id` are defined as raw `BigInteger` fields without foreign key constraints, ensuring audit trail preservation even if users or patients are archived.
2. **Double-Layered Append-Only Enforcement:**
   - **Database Engine Layer:** MySQL triggers `trg_clinical_audit_no_update` and `trg_clinical_audit_no_delete` (Migration `0005`) prevent UPDATE and DELETE at the engine level.
   - **Application ORM Layer:** SQLAlchemy `before_update` and `before_delete` event listeners raise `PermissionError` if update/delete mutations are attempted in code.

### 4.4 Intentional Deferral of Migrations
Independent Alembic migrations for Clinical Service are **intentionally deferred**:
- During Phase 6, all microservices share the authoritative transitional MySQL database where the schema is authoritatively managed by Django migrations in the monolith (`0004` and `0005`).
- Running standalone migrations or calling `Base.metadata.create_all()` in the microservice would risk table alteration, lock contention, or schema divergence.
- Independent migrations will be introduced in Phase 7 when databases are physically separated.

---

## 4. Environment Variables

| Variable Name | Default Value | Description |
| :--- | :--- | :--- |
| `SERVICE_NAME` | `clinical-service` | Service identifier string |
| `SERVICE_PORT` | `8004` | Service HTTP listening port |
| `SERVICE_HOST` | `0.0.0.0` | Service host binding |
| `DEBUG` | `False` | Enable debug logs / SQLAlchemy echo |
| `ENVIRONMENT` | `development` | Deployment environment name |
| `DJANGO_SECRET_KEY` | *(foundation key)* | HMAC-SHA256 secret key shared with Identity Service |
| `DB_HOST` / `MYSQL_HOST` | `127.0.0.1` | MySQL server hostname |
| `DB_PORT` / `MYSQL_PORT` | `3306` | MySQL server port |
| `DB_NAME` / `MYSQL_DATABASE`| `mediconnect` | MySQL database name |
| `DB_USER` / `MYSQL_USER` | `mediconnect_clinical_user` | Dedicated MySQL service user |
| `DB_PASSWORD` / `MYSQL_PASSWORD`| *(configured)* | MySQL database user password |
| `DB_CONNECT_TIMEOUT` | `5` | MySQL connection timeout in seconds |
| `DB_POOL_SIZE` | `5` | SQLAlchemy connection pool size |
| `DB_MAX_OVERFLOW` | `10` | SQLAlchemy maximum overflow connections |
| `DB_POOL_TIMEOUT` | `30` | Seconds to wait before timing out on pool checkout |
| `DB_POOL_RECYCLE` | `1800` | Seconds after which pool connections are recycled |
| `DB_POOL_PRE_PING` | `True` | Actively probe connection viability before checkout |
| `USE_SQLITE_FALLBACK` | `False` | Use in-memory or file SQLite (isolated test mode) |
| `SQLITE_DB_PATH` | `:memory:` | SQLite path when fallback mode is enabled |
| `CORS_ORIGINS` | *(local addresses)* | Comma-separated list of allowed CORS origins |

---

## 5. Local Development Setup

### 5.1 Prerequisites
- Python 3.11+
- Virtual environment with project dependencies

### 5.2 Starting the Service Locally
```powershell
# From the repository root:
cd services/clinical-service

# Copy environment template if not present:
cp .env.example .env

# Run using Uvicorn on Port 8004:
uvicorn app.main:app --host 0.0.0.0 --port 8004 --reload
```

Interactive OpenAPI documentation is available at:
- Swagger UI: `http://localhost:8004/docs`
- ReDoc: `http://localhost:8004/redoc`

---

## 6. Test Execution
The test suite operates entirely in an isolated test harness using SQLite in-memory fallback, guaranteeing zero connection attempts to production or development MySQL databases.

```powershell
# From repository root:
pytest services/clinical-service/tests/ -v

# Or with coverage:
pytest services/clinical-service/tests/ --cov=services/clinical-service/app
```

---

## 7. Database Configuration & Safety Invariants
- **Engine:** SQLAlchemy 2.0 with PyMySQL.
- **Transitional Database:** Connects to the authoritative shared MySQL database instance using dedicated credentials.
- **Strict Invariants:**
  1. **No Automatic Schema Creation:** `Base.metadata.create_all()` is **never** executed during startup.
  2. **No Migrations Run by Service:** All migrations remain managed via Django migrations in the monolith.
  3. **No Schema Mutations:** The service treats the database schema as strictly authoritative and unchangeable by the microservice runtime.
  4. **Credential Protection:** Health probes and logs sanitize and redact database passwords under all circumstances.

---

## 8. Docker Build Instructions

### 8.1 Build the Image
```bash
docker build -t mediconnect-clinical-service:latest -f services/clinical-service/Dockerfile services/clinical-service/
```

### 8.2 Security Attributes
- **Multi-Stage Build:** Dependencies compiled in builder stage; build tools discarded in runtime stage.
- **Non-Root Execution:** Container runs under unprivileged user `appuser` (UID `10001`, GID `10001`).
- **No Embedded Secrets:** Credentials must be supplied via runtime environment variables or Docker secrets.
- **Port:** Exposes and serves on Port `8004`.
- **Healthcheck:** Configured with native 30s interval probe to `http://localhost:8004/health`.

---

## 9. Security Approach
- **Identity Service Authentication:** Clinical Service validates signed HMAC-SHA256 tokens issued by Identity Service using the shared `DJANGO_SECRET_KEY`.
- **Constant-Time Verification:** Signatures are compared using `hmac.compare_digest` to prevent timing attacks.
- **Doctor Identity Authorization:** Doctor authorization is strictly derived from the authenticated token's `user_id` subject claim (`sub`). Client-supplied doctor IDs in query parameters or request bodies are **never** trusted as proof of identity.
- **Credential Masking:** Diagnostic endpoints return safe database metadata (`engine`, `host`, `port`, `database`) and redact passwords from error messages.

---

## 10. Current Implementation Limitations (Phase 6B.1 Scope)
In accordance with Phase 6B.1 boundaries:
1. **Clinical Models:** Clinical domain models (`Consultation`, `Prescription`, etc.) are not yet extracted into SQLAlchemy models.
2. **Clinical Endpoints:** Business endpoints (`/api/v1/consultations`, `/api/v1/prescriptions`, etc.) are not yet implemented.
3. **Outbox Events:** The `clinical_outbox_events` table and publisher are deferred to Phase 6B.2+.
4. **Appointment Service Integration:** The internal API client for synchronizing appointment status is deferred to Phase 6B.2+.

