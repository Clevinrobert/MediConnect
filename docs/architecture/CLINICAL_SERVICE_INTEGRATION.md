# MediConnect — Clinical Service Cross-Service Integration Specification

**Document Version:** 1.0.0  
**Phase:** 6  
**Service:** Clinical Service  
**Port:** 8004  
**Integrated Systems:** Identity Service (8001), Patient & Provider Service (8002), Appointment Service (8003), Django Monolith (8000)

---

## 1. System Topology & Microservices Ecosystem

The MediConnect backend architecture operates across four extracted microservices and the transitional monolith:

```mermaid
graph TD
    Client["Client / Frontend UI"] -->|Port 8000| Monolith["Django Monolith (Transitional)"]
    Client -->|Port 8001| IdentityService["Identity Service (Auth & Tokens)"]
    Client -->|Port 8002| PatientProviderService["Patient & Provider Service"]
    Client -->|Port 8003| AppointmentService["Appointment Service (Scheduling)"]
    Client -->|Port 8004| ClinicalService["Clinical Service (Clinical Encounters)"]

    ClinicalService -->|M2M HTTP: X-Internal-Service-Key| AppointmentService
    ClinicalService -.->|Validates HMAC-SHA256 Tokens| IdentityService
    ClinicalService -.->|Shared MySQL 8.4 DB: Read-Only Views| PatientProviderService
```

### 1.1 Microservice Port Allocations
- **Django Monolith:** Port `8000`
- **Identity Service:** Port `8001`
- **Patient & Provider Service:** Port `8002`
- **Appointment Service:** Port `8003`
- **Clinical Service:** Port `8004`

---

## 2. Authentication & Identity Service Token Interoperability

The Clinical Service does not manage user credentials or issue JWT/HMAC tokens. It relies completely on the **Identity Service (Port 8001)**:

1. **Token Format:** Signed HMAC-SHA256 token in the format `<b64_payload>.<b64_signature>`.
2. **Signature Verification:** Verified using the shared secret `DJANGO_SECRET_KEY` via `app.core.security.TokenVerifier`.
3. **Payload Structure:**
   - `sub`: Subject identifier (raw user ID string, cast to integer).
   - `username`: Human-readable user login handle.
   - `roles`: List of canonical role strings (`DOCTOR`, `PATIENT`, `RECEPTIONIST`, `ADMIN`).
   - `exp`: Unix timestamp indicating token expiration.
4. **Failure Modes:**
   - Malformed token (missing dot or corrupted base64) $\rightarrow$ `401 Unauthorized`.
   - Tampered payload or invalid signature $\rightarrow$ `401 Unauthorized`.
   - Expired timestamp (`exp < now()`) $\rightarrow$ `401 Unauthorized`.

---

## 3. Appointment Service Integration (Port 8003)

### 3.1 The Architectural Challenge
Historically, the Django monolith directly updated the `appointments` table when a consultation started or completed. In a decoupled microservices architecture:
- Clinical Service **owns consultations**, but **must not directly update appointments**.
- Appointment Service **owns appointments**, including the appointment status state machine.
- Monolith's administrative status update endpoint explicitly prohibited transitions to `IN_PROGRESS` or `COMPLETED`.

### 3.2 Machine-to-Machine Internal API
To maintain strict database ownership boundaries, an authenticated internal endpoint was introduced in the Appointment Service:

- **Endpoint:** `POST /api/v1/internal/appointments/{appointment_id}/clinical-status`
- **Authentication:** `X-Internal-Service-Key: <DJANGO_SECRET_KEY>` header.
- **Request Payload:**
```json
{
  "status": "IN_PROGRESS",
  "doctor_id": 1,
  "consultation_id": 10
}
```

### 3.3 State Machine and Independent Validation
In `services/appointment-service/src/services/booking_service.py` (`update_clinical_status`):
1. **Row-Level Locking:** Acquires a `SELECT ... FOR UPDATE` lock on the appointment row.
2. **Doctor Assignment Validation:** Checks `apt.doctor_id == payload.doctor_id`. If mismatched, raises `PermissionError` (403 Forbidden).
3. **Cancelled Rejection:** Rejects transitions on `CANCELLED` appointments with `ValueError` (400 Bad Request).
4. **Idempotency:** If `apt.status == payload.status`, returns cleanly with `{"idempotent": True}`.
5. **State Transition Rules:**
   - `IN_PROGRESS`: Allowed only from `CONFIRMED` or `PENDING`.
   - `COMPLETED`: Allowed only from `IN_PROGRESS` or `CONFIRMED`.
6. **Internal Audit:** Appends an operational audit record in `clinical_audit_logs`.

### 3.4 Resilient HTTP Client (`AppointmentServiceClient`)
The Clinical Service uses `app.services.appointment_client.AppointmentServiceClient` to synchronize status:
- **Timeouts:** 1.0 second connect timeout, 2.0 second read/write timeout.
- **Retries:** 3 attempts with exponential backoff (`0.1s`, `0.2s`, `0.4s`) on transient errors (502, 503, 504, connection drops).
- **Graceful Degradation:** If the Appointment Service is unreachable or returns a server error, the Clinical Service logs an error and allows the clinical consultation encounter to proceed safely rather than crashing the doctor's active clinical workflow. A background reconciliation task can subsequently synchronize the status.

---

## 4. Patient & Provider Service Relationship

The Clinical Service requires access to doctor licensing details and patient demographics for:
- Validating doctor assignment during consultation creation.
- Displaying doctor name, license number, and specialty on ReportLab prescription PDFs.
- Enforcing patient ownership of medical history and prescriptions.

### 4.1 Transitional Shared-Database Navigation
During the current transitional migration phase, all microservices share the same underlying MySQL 8.4 physical database. The Clinical Service defines **read-only auxiliary models** in `app/models/external.py`:
- `User` (`users` table, owned by Identity Service)
- `DoctorProfile` (`doctor_profiles` table, owned by Patient & Provider Service)
- `PatientProfile` (`patient_profiles` table, owned by Patient & Provider Service)
- `Appointment` (`appointments` table, owned by Appointment Service)

**Strict Boundary:** Clinical Service NEVER issues `INSERT`, `UPDATE`, or `DELETE` statements against these external tables.

---

## 5. Storage Architecture and Document Directory Structure

Electronic prescription PDFs are stored on the filesystem under the configured root:
- **Environment Variable:** `MEDICONNECT_DOCUMENT_ROOT`
- **Default Location:** `<PROJECT_ROOT>/protected_documents/prescriptions/`
- **File Layout:** Organized by issue year and month to avoid inode exhaustion in a single directory:
  ```
  protected_documents/prescriptions/
  └── 2026/
      └── 11/
          ├── 550e8400-e29b-41d4-a716-446655440000.pdf
          └── 7b2e9112-c38d-4f11-9a22-112233445566.pdf
  ```
- **Path Traversal Defense:** `PrescriptionDocumentService.resolve_safe_path` resolves relative paths against the root and verifies `resolved_path.is_relative_to(root)`. Any attempt to traverse with `..` or access absolute host paths outside the root raises `PermissionError`.

---

## 6. Monolith Frontend Compatibility

The legacy Django monolith frontend (`MediConnect-main/backend/django_app/apps/core/views.py`) remains 100% operational:
- All six clinical tables retain exact database schema parity.
- Existing Django ORM models can read and write to the same database without schema conflicts.
- Frontend templates and routes function without modification during gradual traffic migration.

