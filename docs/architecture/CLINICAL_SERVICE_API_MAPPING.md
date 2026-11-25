# MediConnect — Phase 6A: Clinical Service API Mapping Specification

**Document Reference:** `docs/architecture/CLINICAL_SERVICE_API_MAPPING.md`  
**Date:** November 23, 2026  
**Status:** **SPECIFICATION COMPLETE (READ-ONLY INSPECTION)**  
**Target Migration Phase:** Phase 6 (Clinical Service Extraction)  
**Author:** Senior API Architect & Backend Engineer  

---

## 1. Executive Summary

This document maps all clinical consultation, digital prescription, medical history, and clinical document download endpoints across the MediConnect monolith. It establishes the canonical REST API routes for the extracted **Clinical Service** (Port 8004), identifies existing Django server-rendered views, maps request/response schemas, and defines compatibility aliases required to preserve zero disruptions to the Django frontend.

---

## 2. Comprehensive Endpoint Inventory

The clinical domain consists of 12 distinct API operations and 6 Django template routes.

```
+-----------------------------------------------------------------------------------------------------------------------------+
|                                              CLINICAL SERVICE ROUTE INVENTORY                                               |
+--------+-----------------------------------------------+-----------------------------------+--------------------+-----------+
| Method | Path                                          | Handler / View Function           | Allowed Roles      | Auth Type |
+--------+-----------------------------------------------+-----------------------------------+--------------------+-----------+
| POST   | /api/v1/consultations/start                   | start_consultation                | DOCTOR             | JWT Bearer|
| GET    | /api/v1/consultations/{consultation_id}       | get_consultation                  | DOCTOR, PATIENT    | JWT Bearer|
| PUT    | /api/v1/consultations/{consultation_id}/draft | save_consultation_draft           | DOCTOR             | JWT Bearer|
| POST   | /api/v1/consultations/{consultation_id}/complete complete_consultation             | DOCTOR             | JWT Bearer|
| POST   | /api/v1/consultations/{consultation_id}/amendments add_amendment                   | DOCTOR             | JWT Bearer|
| GET    | /api/v1/prescriptions                         | list_prescriptions                | DOCTOR, PATIENT    | JWT Bearer|
| POST   | /api/v1/prescriptions                         | create_prescription_draft         | DOCTOR             | JWT Bearer|
| GET    | /api/v1/prescriptions/{prescription_id}       | get_prescription                  | DOCTOR, PATIENT    | JWT Bearer|
| PUT    | /api/v1/prescriptions/{prescription_id}       | update_prescription_draft         | DOCTOR             | JWT Bearer|
| POST   | /api/v1/prescriptions/{prescription_id}/issue | issue_prescription                | DOCTOR             | JWT Bearer|
| POST   | /api/v1/prescriptions/{prescription_id}/cancel| cancel_prescription               | DOCTOR             | JWT Bearer|
| GET    | /api/v1/prescriptions/{prescription_id}/download download_prescription_pdf        | DOCTOR, PATIENT    | JWT Bearer|
+--------+-----------------------------------------------+-----------------------------------+--------------------+-----------+
| GET/POST /doctor/consultation/<int:appointment_id>/    | doctor_consultation_workspace_view| DOCTOR             | Session   |
| GET    | /patient/history/                             | patient_history_view              | PATIENT            | Session   |
| GET    | /patient/consultation/<int:consultation_id>/   | patient_consultation_detail_view  | PATIENT            | Session   |
| GET    | /patient/prescriptions/                       | patient_prescriptions_view        | PATIENT            | Session   |
| GET    | /patient/prescriptions/<int:id>/download/     | patient_prescription_download_view| PATIENT            | Session   |
| GET    | /doctor/prescriptions/<int:id>/download/      | doctor_prescription_download_view | DOCTOR             | Session   |
+--------+-----------------------------------------------+-----------------------------------+--------------------+-----------+
```

---

## 3. Detailed REST Endpoint Specifications

### 3.1 Consultations API (`/api/v1/consultations`)

#### Endpoint 1: Start Consultation Encounter
- **HTTP Method:** `POST`
- **Route:** `/api/v1/consultations/start`
- **Purpose:** Initiates a clinical encounter for a confirmed appointment. Idempotent.
- **Access Control:** `DOCTOR` only (must be assigned to appointment).
- **Request Schema (`ConsultationStartRequest`):**
  ```json
  {
    "appointment_id": 105
  }
  ```
- **Response Schema (`201 Created`):**
  ```json
  {
    "id": 42,
    "appointment_id": 105,
    "patient_id": 12,
    "patient_name": "john_doe",
    "doctor_id": 3,
    "doctor_name": "Dr. sarah_smith",
    "status": "IN_PROGRESS",
    "chief_complaint": "Persistent chest tightness",
    "examination_notes": "",
    "diagnosis": "",
    "treatment_plan": "",
    "started_at": "2026-11-23T10:05:00Z",
    "completed_at": null,
    "created_at": "2026-11-23T10:05:00Z",
    "updated_at": "2026-11-23T10:05:00Z",
    "amendments": [],
    "prescriptions": []
  }
  ```
- **Error Responses:**
  - `400 Bad Request`: Cancelled appointment or invalid appointment ID.
  - `403 Forbidden`: Caller is not a doctor or not the assigned physician.

#### Endpoint 2: Get Consultation Details
- **HTTP Method:** `GET`
- **Route:** `/api/v1/consultations/{consultation_id}`
- **Purpose:** Retrieves full clinical encounter, amendments, and linked prescriptions.
- **Access Control:** Assigned `DOCTOR` or owning `PATIENT`.
- **Privacy Enforcement:** If caller is a `PATIENT`, request is rejected with `403 Forbidden` if status is `IN_PROGRESS`. Patients can strictly view completed encounters only.
- **Response Schema (`200 OK`):** Conforms to serialized consultation dictionary.

#### Endpoint 3: Save Consultation Draft Notes
- **HTTP Method:** `PUT`
- **Route:** `/api/v1/consultations/{consultation_id}/draft`
- **Purpose:** Autosaves work-in-progress clinical notes, exam findings, and treatment plans.
- **Access Control:** Treating `DOCTOR` only.
- **Request Schema (`ConsultationDraftRequest`):**
  ```json
  {
    "chief_complaint": "Persistent chest tightness",
    "examination_notes": "BP 135/85, HR 78 bpm, regular rhythm, clear chest.",
    "diagnosis": "Atypical angina pectoris",
    "treatment_plan": "Rest, sublingual nitroglycerin PRN, schedule treadmill ECG."
  }
  ```
- **Validation:** Rejected with `400 Bad Request` if status is already `COMPLETED`.

#### Endpoint 4: Complete Consultation
- **HTTP Method:** `POST`
- **Route:** `/api/v1/consultations/{consultation_id}/complete`
- **Purpose:** Finalizes and locks clinical documentation. Synchronizes appointment status to `COMPLETED`.
- **Access Control:** Treating `DOCTOR` only.
- **Response Schema (`200 OK`):** Returns serialized consultation with `status: "COMPLETED"`, `completed_at` populated.

#### Endpoint 5: Add Consultation Amendment
- **HTTP Method:** `POST`
- **Route:** `/api/v1/consultations/{consultation_id}/amendments`
- **Purpose:** Non-destructively attaches an auditable clinical addendum to a completed consultation.
- **Access Control:** Treating `DOCTOR` only.
- **Request Schema (`ConsultationAmendmentRequest`):**
  ```json
  {
    "amendment_note": "Patient called to report mild headache after first nitroglycerin dose; advised to rest supine.",
    "reason": "Post-encounter patient follow-up phone call"
  }
  ```
- **Response Schema (`201 Created`):**
  ```json
  {
    "id": 7,
    "consultation_id": 42,
    "amended_by_name": "dr_smith",
    "amendment_note": "...",
    "reason": "Post-encounter patient follow-up phone call",
    "created_at": "2026-11-23T14:30:00Z"
  }
  ```

---

### 3.2 Prescriptions API (`/api/v1/prescriptions`)

#### Endpoint 6: List Prescriptions
- **HTTP Method:** `GET`
- **Route:** `/api/v1/prescriptions`
- **Query Parameters:** `patient_id` (optional), `status` (optional), `page` (default 1), `page_size` (default 20).
- **Access Scoping:**
  - `PATIENT`: Filtered to own patient profile; `DRAFT` status is strictly excluded.
  - `DOCTOR`: Filtered to authored prescriptions.

#### Endpoint 7: Create Prescription Draft
- **HTTP Method:** `POST`
- **Route:** `/api/v1/prescriptions`
- **Access Control:** Treating `DOCTOR` only.
- **Request Schema (`PrescriptionCreateRequest`):**
  ```json
  {
    "consultation_id": 42,
    "clinical_notes": "Take after meals. Avoid driving if dizzy.",
    "items": [
      {
        "medication_name": "Atorvastatin Calcium",
        "strength": "20 mg",
        "dosage": "1 tablet",
        "route": "Oral",
        "frequency": "Once daily at bedtime",
        "duration": "30 days",
        "quantity": "30 tablets",
        "instructions": "Swallow whole with water."
      }
    ]
  }
  ```
- **Validation:** Minimum 1 medication item required. Generates unique `RX-YYYYMMDD-<uuid>` number.

#### Endpoint 8: Update Prescription Draft
- **HTTP Method:** `PUT`
- **Route:** `/api/v1/prescriptions/{prescription_id}`
- **Access Control:** Treating `DOCTOR` only.
- **Validation:** Strictly rejected if status is `ISSUED` or `CANCELLED`.

#### Endpoint 9: Issue Prescription
- **HTTP Method:** `POST`
- **Route:** `/api/v1/prescriptions/{prescription_id}/issue`
- **Access Control:** Treating `DOCTOR` only.
- **Effect:** Transitions status to `ISSUED`. Locks prescription from further edits. Triggers PDF document generation and patient notification. Idempotent.

#### Endpoint 10: Cancel Prescription
- **HTTP Method:** `POST`
- **Route:** `/api/v1/prescriptions/{prescription_id}/cancel`
- **Access Control:** Prescribing `DOCTOR` only.
- **Request Schema (`PrescriptionCancelRequest`):**
  ```json
  {
    "reason": "Adverse drug reaction reported by patient."
  }
  ```

#### Endpoint 11: Download Prescription PDF
- **HTTP Method:** `GET`
- **Route:** `/api/v1/prescriptions/{prescription_id}/download`
- **Access Control:** Owning `PATIENT` or prescribing `DOCTOR`.
- **Response:** Binary stream (`application/pdf`) via `FileResponse` with cryptographic SHA-256 integrity verification.

---

## 4. Frontend Integration & URL Mapping Matrix

The Django monolith serves server-rendered HTML views that internally invoke the service methods. To maintain zero downtime during extraction, the frontend views can be adapted to call the Clinical Service via HTTP:

| Django Template View | URL Pattern | Monolith Service Method | Target Clinical Microservice Endpoint |
| :--- | :--- | :--- | :--- |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `ConsultationService.start_consultation` | `POST /api/v1/consultations/start` |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `ConsultationService.save_consultation_draft` | `PUT /api/v1/consultations/{id}/draft` |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `ConsultationService.complete_consultation` | `POST /api/v1/consultations/{id}/complete` |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `ConsultationService.add_amendment` | `POST /api/v1/consultations/{id}/amendments` |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `PrescriptionService.create_prescription_draft` | `POST /api/v1/prescriptions` |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `PrescriptionService.issue_prescription` | `POST /api/v1/prescriptions/{id}/issue` |
| `doctor_consultation_workspace_view` | `/doctor/consultation/<apt_id>/` | `PrescriptionService.cancel_prescription` | `POST /api/v1/prescriptions/{id}/cancel` |
| `patient_history_view` | `/patient/history/` | `ConsultationService.get_patient_clinical_history` | `GET /api/v1/patients/{id}/clinical-history` |
| `patient_consultation_detail_view` | `/patient/consultation/<cons_id>/`| `ConsultationService.get_consultation` | `GET /api/v1/consultations/{id}` |
| `patient_prescriptions_view` | `/patient/prescriptions/` | `PrescriptionService.list_prescriptions` | `GET /api/v1/prescriptions` |
| `patient_prescription_download_view`| `/patient/prescriptions/<id>/download/`| `PrescriptionDocumentService.get_document_for_download` | `GET /api/v1/prescriptions/{id}/download` |
| `doctor_prescription_download_view` | `/doctor/prescriptions/<id>/download/` | `PrescriptionDocumentService.get_document_for_download` | `GET /api/v1/prescriptions/{id}/download` |

---

## 5. Cross-Service Internal API Contract (Appointment Service Dependency)

### 5.1 Analysis of Existing Appointment Service Endpoints
- `PATCH /api/v1/admin/appointments/{appointment_id}/status`: Admin-only; strictly forbids transitions to `IN_PROGRESS` or `COMPLETED` (`BookingService.admin_update_status` explicitly raises `ValueError: Administrative transition to '{new_status}' is strictly forbidden. Only the attending doctor can initiate or complete a clinical consultation.`).
- Existing endpoints do NOT allow machine-to-machine clinical status transitions.

### 5.2 Proposed Authenticated Internal Endpoint on Appointment Service
- **HTTP Method:** `POST`
- **Route:** `/api/v1/internal/appointments/{appointment_id}/clinical-status`
- **Purpose:** Securely transitions an appointment to `IN_PROGRESS` or `COMPLETED` during clinical encounter lifecycles.
- **Authentication & Authorization:**
  - Authenticated via internal machine-to-machine service token / header: `X-Internal-Service-Key: <SECRET>`.
  - Browser/client access is blocked (`401 Unauthorized` / `403 Forbidden`).
- **Request Schema (`AppointmentClinicalStatusUpdate`):**
  ```json
  {
    "status": "IN_PROGRESS",
    "consultation_id": 42,
    "doctor_id": 15
  }
  ```
- **State Validation Rules:**
  - To `IN_PROGRESS`: Allowed only if current status is `CONFIRMED` (or already `IN_PROGRESS` for idempotency) and `doctor_id` matches.
  - To `COMPLETED`: Allowed only if current status is `IN_PROGRESS` (or already `COMPLETED` for idempotency) and `doctor_id` matches.
  - If current status is `CANCELLED`: Rejected with `409 Conflict`.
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

