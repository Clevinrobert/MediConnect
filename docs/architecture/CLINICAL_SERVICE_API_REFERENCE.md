# MediConnect — Clinical Service API Reference Manual

**Document Version:** 1.0.0  
**Service:** Clinical Service  
**Port:** 8004  
**Base Path:** `/api/v1`  
**Authentication:** `Authorization: Bearer <HMAC-SHA256 Token>`

---

## 1. System Health & Probes

### 1.1 Root Service Metadata
- **Method / Endpoint:** `GET /`
- **Authentication:** Public
- **Description:** Returns service identifier, version, and documentation URLs.
- **Success Response (200 OK):**
```json
{
  "service": "clinical-service",
  "version": "1.0.0",
  "status": "healthy",
  "description": "MediConnect Clinical & Prescription Microservice",
  "docs": "/docs",
  "health": "/health"
}
```

### 1.2 Liveness Probe
- **Method / Endpoint:** `GET /health` (also mounted at `GET /api/v1/health`)
- **Authentication:** Public
- **Success Response (200 OK):**
```json
{
  "status": "ok",
  "service": "clinical-service",
  "timestamp": "2026-11-23T18:42:00Z"
}
```

### 1.3 Readiness Probe
- **Method / Endpoint:** `GET /ready`
- **Authentication:** Public
- **Description:** Verifies database connectivity via `SELECT 1;`.
- **Success Response (200 OK):**
```json
{
  "status": "ready",
  "service": "clinical-service",
  "database": {
    "connected": true,
    "message": "Database connection active and responsive",
    "info": {
      "engine": "MySQL",
      "host": "localhost",
      "port": 3306,
      "database": "mediconnect_db"
    }
  }
}
```
- **Failure Response (503 Service Unavailable):**
```json
{
  "status": "not_ready",
  "service": "clinical-service",
  "database": {
    "connected": false,
    "message": "Database connectivity check failed: Connection refused"
  }
}
```

---

## 2. Consultations API

### 2.1 Start Clinical Consultation
- **Method / Endpoint:** `POST /api/v1/consultations/start`
- **Allowed Roles:** `DOCTOR`
- **Description:** Initiates an encounter for an appointment. Idempotent: returns existing record if already started. Verifies assigned doctor identity. Synchronizes appointment status to `IN_PROGRESS` via Appointment Service internal API.
- **Request Body (`application/json`):**
```json
{
  "appointment_id": 101
}
```
- **Success Response (201 Created):**
```json
{
  "id": 1,
  "appointment_id": 101,
  "patient_id": 2,
  "doctor_id": 1,
  "status": "IN_PROGRESS",
  "chief_complaint": "Migraine headache and light sensitivity",
  "examination_notes": "",
  "diagnosis": "",
  "treatment_plan": "",
  "started_at": "2026-11-23T09:00:00Z",
  "completed_at": null,
  "created_at": "2026-11-23T09:00:00Z",
  "updated_at": "2026-11-23T09:00:00Z",
  "amendments": [],
  "prescriptions": []
}
```
- **Error Responses:**
  - `400 Bad Request`: Appointment cancelled or not found.
  - `403 Forbidden`: Requesting doctor is not the assigned doctor.

---

### 2.2 Get Consultation Details
- **Method / Endpoint:** `GET /api/v1/consultations/{consultation_id}`
- **Allowed Roles:** `DOCTOR`, `PATIENT`
- **Description:** Retrieves consultation encounter. Doctors may view their own encounters. Patients may view their completed encounters. Patients are blocked from viewing `IN_PROGRESS` draft consultations.
- **Success Response (200 OK):** Conforms to `ConsultationResponse`.
- **Error Responses:**
  - `403 Forbidden`: Caller is not treating doctor or owning patient (or patient attempted to view incomplete consultation).
  - `404 Not Found`: Consultation ID does not exist.

---

### 2.3 Save Consultation Draft Notes
- **Method / Endpoint:** `PUT /api/v1/consultations/{consultation_id}/draft`
- **Allowed Roles:** `DOCTOR`
- **Description:** Auto-saves clinical notes, symptoms, and preliminary diagnosis. Forbidden once consultation is `COMPLETED`.
- **Request Body (`application/json`):**
```json
{
  "chief_complaint": "Severe migraine with photophobia",
  "examination_notes": "PERRL, cranial nerves II-XII intact",
  "diagnosis": "Acute Migraine with Aura",
  "treatment_plan": "Sumatriptan 50mg PRN"
}
```
- **Success Response (200 OK):** Conforms to `ConsultationResponse`.
- **Error Responses:**
  - `400 Bad Request`: Consultation is already `COMPLETED`.
  - `403 Forbidden`: Requesting doctor is not treating doctor.

---

### 2.4 Complete Clinical Consultation
- **Method / Endpoint:** `POST /api/v1/consultations/{consultation_id}/complete`
- **Allowed Roles:** `DOCTOR`
- **Description:** Locks consultation from further direct editing. Sets `completed_at` timestamp. Synchronizes appointment status to `COMPLETED` via Appointment Service internal API.
- **Success Response (200 OK):** Conforms to `ConsultationResponse` with `status: "COMPLETED"`.
- **Error Responses:**
  - `400 Bad Request`: Consultation not in `IN_PROGRESS` status.
  - `403 Forbidden`: Requesting doctor is not treating doctor.

---

### 2.5 Add Consultation Amendment
- **Method / Endpoint:** `POST /api/v1/consultations/{consultation_id}/amendments`
- **Allowed Roles:** `DOCTOR`
- **Description:** Appends an auditable, immutable correction or addendum to a `COMPLETED` consultation.
- **Request Body (`application/json`):**
```json
{
  "amendment_note": "Patient called back stating history of allergy to NSAIDs.",
  "reason": "Late patient disclosure during follow-up"
}
```
- **Success Response (201 Created):**
```json
{
  "id": 1,
  "consultation_id": 1,
  "amended_by_name": "dr_sarah",
  "amendment_note": "Patient called back stating history of allergy to NSAIDs.",
  "reason": "Late patient disclosure during follow-up",
  "created_at": "2026-11-23T10:15:00Z"
}
```
- **Error Responses:**
  - `400 Bad Request`: Consultation is not `COMPLETED`, or missing reason/note.
  - `403 Forbidden`: Requesting doctor is not treating doctor.

---

### 2.6 List Consultation Amendments
- **Method / Endpoint:** `GET /api/v1/consultations/{consultation_id}/amendments`
- **Allowed Roles:** `DOCTOR`, `PATIENT`
- **Description:** Lists chronological amendments for a consultation.
- **Success Response (200 OK):** List of `AmendmentResponse`.

---

## 3. Patient Clinical History API

### 3.1 Get Patient Clinical History
- **Method / Endpoint:** `GET /api/v1/patients/{patient_id}/clinical-history`
- **Allowed Roles:** `DOCTOR`, `PATIENT`
- **Query Parameters:** `page` (default 1), `page_size` (default 20, max 100).
- **Description:** Returns historical completed consultations and issued prescriptions. Receptionists and Administrators are strictly blocked. Patients may only view their own history.
- **Success Response (200 OK):**
```json
{
  "patient_id": 2,
  "total_consultations": 3,
  "page": 1,
  "page_size": 20,
  "consultations": [
    {
      "id": 1,
      "appointment_id": 101,
      "patient_id": 2,
      "doctor_id": 1,
      "status": "COMPLETED",
      "chief_complaint": "Severe migraine",
      "examination_notes": "Normal cranial nerves",
      "diagnosis": "Migraine with Aura",
      "treatment_plan": "Sumatriptan 50mg PRN",
      "started_at": "2026-11-23T09:00:00Z",
      "completed_at": "2026-11-23T09:25:00Z",
      "amendments": [],
      "prescriptions": []
    }
  ]
}
```

---

## 4. Prescriptions API

### 4.1 Create Prescription Draft
- **Method / Endpoint:** `POST /api/v1/prescriptions`
- **Allowed Roles:** `DOCTOR`
- **Description:** Creates an electronic prescription in `DRAFT` status tied to a consultation. Requires at least one valid medication item.
- **Request Body (`application/json`):**
```json
{
  "consultation_id": 1,
  "clinical_notes": "Take medication after food",
  "items": [
    {
      "medication_name": "Amoxicillin",
      "strength": "500mg",
      "dosage": "1 capsule",
      "route": "Oral",
      "frequency": "TID",
      "duration": "7 days",
      "quantity": "21 capsules",
      "instructions": "Complete full course"
    }
  ]
}
```
- **Success Response (201 Created):**
```json
{
  "id": 1,
  "consultation_id": 1,
  "patient_id": 2,
  "doctor_id": 1,
  "prescription_number": "RX-20261123-A1B2C3D4",
  "status": "DRAFT",
  "clinical_notes": "Take medication after food",
  "issued_at": null,
  "cancellation_reason": "",
  "cancelled_at": null,
  "created_at": "2026-11-23T09:10:00Z",
  "items": [
    {
      "id": 1,
      "medication_name": "Amoxicillin",
      "strength": "500mg",
      "dosage": "1 capsule",
      "route": "Oral",
      "frequency": "TID",
      "duration": "7 days",
      "quantity": "21 capsules",
      "instructions": "Complete full course"
    }
  ],
  "document": null
}
```

---

### 4.2 Update Prescription Draft
- **Method / Endpoint:** `PUT /api/v1/prescriptions/{prescription_id}/draft`
- **Allowed Roles:** `DOCTOR`
- **Description:** Replaces medication items and updates notes on a `DRAFT` prescription. Forbidden once `ISSUED` or `CANCELLED`.
- **Success Response (200 OK):** Conforms to `PrescriptionResponse`.

---

### 4.3 Issue Prescription
- **Method / Endpoint:** `POST /api/v1/prescriptions/{prescription_id}/issue`
- **Allowed Roles:** `DOCTOR`
- **Description:** Formally transitions status from `DRAFT` to `ISSUED`. Locks prescription against further item alterations. Records `issued_at` timestamp.
- **Success Response (200 OK):** Conforms to `PrescriptionResponse` with `status: "ISSUED"`.

---

### 4.4 Cancel Prescription
- **Method / Endpoint:** `POST /api/v1/prescriptions/{prescription_id}/cancel`
- **Allowed Roles:** `DOCTOR`
- **Description:** Cancels active prescription. Requires a mandatory clinical reason.
- **Request Body (`application/json`):**
```json
{
  "reason": "Patient developed allergic skin rash; switching to alternative antibiotic."
}
```
- **Success Response (200 OK):** Conforms to `PrescriptionResponse` with `status: "CANCELLED"`.

---

### 4.5 List Prescriptions
- **Method / Endpoint:** `GET /api/v1/prescriptions`
- **Allowed Roles:** `DOCTOR`, `PATIENT`
- **Query Parameters:** `patient_id`, `doctor_id`, `status`, `page`, `page_size`.
- **Description:** Scoped to caller's identity. Patients view their own issued prescriptions; doctors view prescriptions authored by them. Receptionists and Admins are denied.

---

### 4.6 Get Prescription Details
- **Method / Endpoint:** `GET /api/v1/prescriptions/{prescription_id}`
- **Allowed Roles:** `DOCTOR`, `PATIENT`
- **Description:** Retrieves prescription by ID. Patients cannot view `DRAFT` prescriptions.

---

## 5. Prescription Documents API

### 5.1 Generate Document PDF
- **Method / Endpoint:** `POST /api/v1/prescriptions/{prescription_id}/document/generate`
- **Allowed Roles:** `DOCTOR`, `ADMIN`
- **Description:** Generates a production ReportLab A4 PDF for an `ISSUED` prescription. Computes SHA-256 cryptographic hash and registers file metadata.
- **Success Response (201 Created):**
```json
{
  "document_uuid": "550e8400-e29b-41d4-a716-446655440000",
  "file_path": "2026/11/550e8400-e29b-41d4-a716-446655440000.pdf",
  "file_checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "file_size_bytes": 14285,
  "generated_at": "2026-11-23T09:15:00Z"
}
```

---

### 5.2 Download Prescription PDF
- **Method / Endpoint:** `GET /api/v1/prescriptions/{prescription_id}/download`
- **Allowed Roles:** `DOCTOR`, `PATIENT`, `ADMIN`
- **Description:** Verifies SHA-256 hash on disk before streaming. Streams PDF with `Content-Type: application/pdf` and `Content-Disposition: inline`.
- **Response Headers:**
  - `Content-Type`: `application/pdf`
  - `Content-Disposition`: `inline; filename="Prescription_RX-20261123-A1B2C3D4.pdf"`
  - `X-Document-UUID`: `550e8400-e29b-41d4-a716-446655440000`
  - `X-Document-SHA256`: `<sha256-hex>`
- **Error Responses:**
  - `403 Forbidden`: Caller lacks permission or document failed SHA-256 verification (tampered).
  - `404 Not Found`: File missing on disk.

---

### 5.3 Verify Document Integrity
- **Method / Endpoint:** `GET /api/v1/prescriptions/{prescription_id}/document/verify`
- **Allowed Roles:** `DOCTOR`, `PATIENT`, `ADMIN`
- **Description:** Cryptographically compares registered SHA-256 checksum and size with physical file on disk.
- **Success Response (200 OK — Intact File):**
```json
{
  "valid": true,
  "document_uuid": "550e8400-e29b-41d4-a716-446655440000",
  "checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "file_size_bytes": 14285,
  "message": "Cryptographic SHA-256 checksum and size match exactly. Document is authentic."
}
```
- **Response (200 OK — Tampered File):**
```json
{
  "valid": false,
  "document_uuid": "550e8400-e29b-41d4-a716-446655440000",
  "checksum_sha256": "modified_hash_detected...",
  "file_size_bytes": 14350,
  "message": "Cryptographic checksum mismatch. Document has been modified or corrupted."
}
```

---

## 6. Clinical Audit API

### 6.1 List Clinical Audit Logs
- **Method / Endpoint:** `GET /api/v1/audit/clinical-logs`
- **Allowed Roles:** `ADMIN` strictly
- **Query Parameters:** `patient_id`, `action`, `resource_type`, `limit` (max 200), `offset`.
- **Description:** Administrative query endpoint for regulatory compliance and access inspection. All confidential medical fields are redacted.
- **Success Response (200 OK):**
```json
{
  "total": 1,
  "limit": 50,
  "offset": 0,
  "items": [
    {
      "id": 1,
      "actor_id": 1,
      "actor_username": "dr_sarah",
      "actor_role": "DOCTOR",
      "action": "CONSULTATION_START",
      "resource_type": "Appointment",
      "resource_id": "101",
      "patient_id": 2,
      "ip_address": "127.0.0.1",
      "timestamp": "2026-11-23T09:00:00Z",
      "outcome": "SUCCESS",
      "metadata": {
        "symptoms": "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]",
        "code": "ROUTINE"
      }
    }
  ]
}
```
- **Error Responses:**
  - `401 Unauthorized`: Missing or invalid bearer token.
  - `403 Forbidden`: Non-admin role attempted to access.

