# MediConnect — Phase 6A: Clinical Service Architecture Audit

**Document Reference:** `docs/architecture/CLINICAL_SERVICE_AUDIT.md`  
**Date of Audit:** November 23, 2026  
**Status:** **AUDIT COMPLETE (READ-ONLY INSPECTION)**  
**Target Migration Phase:** Phase 6 (Clinical Service Extraction — Port 8004)  
**Author:** Senior Backend Architect, Microservices & Database Engineering Team  

---

## 1. Executive Summary

This document represents the comprehensive architectural audit of the clinical consultations, medical records, digital prescriptions, and clinical audit subsystems in the MediConnect monolith.

The Clinical Service represents the authoritative core for patient encounters, clinical documentation, electronic prescriptions, medical record history, tamper-evident document generation, and immutable clinical audit logging. It enforces the strictest security, privacy, and regulatory boundaries within MediConnect (HIPAA/GDPR compliance, tamper-evident audit trails, and strict separation of administrative vs. clinical data).

### Scope of the Clinical Domain:
- **Owned Tables (6):**
  1. `consultations`
  2. `consultation_amendments`
  3. `prescriptions`
  4. `prescription_items`
  5. `prescription_documents`
  6. `clinical_audit_logs`
- **Monolith Source Files Inspected:**
  - `backend/django_app/apps/core/models.py` (lines 480–748)
  - `backend/django_app/apps/core/migrations/0004_add_clinical_consultations_prescriptions_audit.py`
  - `backend/django_app/apps/core/migrations/0005_add_clinical_audit_triggers.py`
  - `backend/shared/services/consultation_service.py` (lines 1–493)
  - `backend/shared/services/prescription_service.py` (lines 1–426)
  - `backend/shared/services/prescription_document_service.py` (lines 1–751)
  - `backend/shared/services/clinical_audit_service.py` (lines 1–106)
  - `backend/shared/services/notification_service.py` (lines 402–447)
  - `backend/fastapi_app/api/v1/consultations.py` (lines 1–175)
  - `backend/fastapi_app/api/v1/prescriptions.py` (lines 1–262)
  - `backend/django_app/apps/core/views.py` (lines 1680–2270)
  - `backend/django_app/apps/core/forms.py` (lines 10–120)
  - `backend/django_app/apps/core/urls.py` (lines 84–93)
  - `backend/django_app/apps/core/admin.py` (lines 110–159)
  - `tests/backend/test_clinical_foundation.py`
  - `tests/backend/test_consultation_workspace.py`
  - `tests/backend/test_patient_history_portal.py`
  - `tests/backend/test_prescription_documents.py`

---

## 2. Monolith Clinical Architecture & System Boundaries

In the monolith, clinical functionality is split across a shared service layer (`backend/shared/services/`), Django server-rendered views with template forms (`backend/django_app/apps/core/`), and modern FastAPI REST endpoints (`backend/fastapi_app/api/v1/`).

```
+---------------------------------------------------------------------------------------------------+
|                                  MONOLITH CLINICAL SUBSYSTEM                                       |
+---------------------------------------------------------------------------------------------------+
|  PRESENTATION LAYER:                                                                              |
|  - Django Template Views:                                                                         |
|      /doctor/consultation/<apt_id>/      -> doctor_consultation_workspace_view                        |
|      /patient/history/                   -> patient_history_view                                  |
|      /patient/consultation/<cons_id>/    -> patient_consultation_detail_view                       |
|      /patient/prescriptions/             -> patient_prescriptions_view                            |
|      /patient/prescriptions/<id>/download/ -> patient_prescription_download_view                  |
|      /doctor/prescriptions/<id>/download/  -> doctor_prescription_download_view                   |
|  - FastAPI REST Endpoints (api/v1/):                                                              |
|      /api/v1/consultations/*             -> start, draft, complete, amendments                    |
|      /api/v1/prescriptions/*             -> list, draft, update, issue, cancel, download          |
+---------------------------------------------------------------------------------------------------+
|  SERVICE / DOMAIN LAYER:                                                                          |
|  - ConsultationService: Encounter lifecycle, draft notes, completion lock, non-destructive addenda|
|  - PrescriptionService: Line-item validation, collision-safe numbering, immutable issuance       |
|  - PrescriptionDocumentService: ReportLab A4 rendering, SHA-256 checksums, atomic file writes     |
|  - ClinicalAuditService: Append-only audit logging, confidential note sanitization                |
+---------------------------------------------------------------------------------------------------+
|  PERSISTENCE LAYER (MySQL InnoDB):                                                                |
|  - consultations (1:1 with appointments)                                                          |
|  - consultation_amendments (1:N with consultations)                                               |
|  - prescriptions (1:N with consultations)                                                         |
|  - prescription_items (1:N with prescriptions)                                                    |
|  - prescription_documents (1:1 with prescriptions)                                                |
|  - clinical_audit_logs (append-only table with MySQL BEFORE UPDATE/DELETE triggers)               |
+---------------------------------------------------------------------------------------------------+
```

---

## 3. End-to-End Clinical Workflows

### 3.1 Consultation Initiation (`start_consultation`)
1. **Trigger:** Doctor opens the consultation workspace (`/doctor/consultation/<appointment_id>/`) or calls `POST /api/v1/consultations/start`.
2. **Authorization:** Authenticated user must have `DOCTOR` role. Must match the assigned physician on the appointment (`apt.doctor.user_id == requesting_user_id`).
3. **Preconditions:**
   - Appointment must exist and must not be in `CANCELLED` status.
   - If a consultation already exists for this appointment, the operation is **idempotent**: it returns the existing consultation record without creating duplicates.
4. **State Transitions:**
   - Creates a new `Consultation` record with `status = 'IN_PROGRESS'`.
   - Copies `apt.reason_for_visit` into `consultation.chief_complaint`.
   - Synchronizes `Appointment.status` to `'IN_PROGRESS'`.
   - Logs `CONSULTATION_START` in `clinical_audit_logs`.

### 3.2 Consultation Draft Documentation (`save_consultation_draft`)
1. **Trigger:** Doctor autosaves or clicks "Save Notes" in workspace, or calls `PUT /api/v1/consultations/{id}/draft`.
2. **Authorization:** Only the assigned treating doctor can edit drafts.
3. **Locking & Validation:**
   - Evaluated inside `transaction.atomic()` with `select_for_update()`.
   - Strictly rejected if `consultation.status == 'COMPLETED'`. Completed consultations cannot be overwritten; they require amendments.
4. **State Persistence:**
   - Updates `chief_complaint`, `examination_notes`, `diagnosis`, `treatment_plan`.
   - If medication items are submitted alongside notes, creates or updates an associated `DRAFT` prescription.
   - Logs `CONSULTATION_UPDATE` in `clinical_audit_logs`.

### 3.3 Consultation Finalization & Locking (`complete_consultation`)
1. **Trigger:** Doctor clicks "Complete Consultation", or calls `POST /api/v1/consultations/{id}/complete`.
2. **Authorization:** Treating doctor only.
3. **Transaction Flow:**
   - Acquired under `select_for_update()`.
   - If already `COMPLETED`, returns idempotently.
   - Sets `consultation.status = 'COMPLETED'`, `consultation.completed_at = timezone.now()`.
   - Synchronizes `Appointment.status = 'COMPLETED'`.
   - Schedules post-commit notification: `transaction.on_commit(lambda: NotificationService.notify_consultation_completed(c.id))`.
   - Logs `CONSULTATION_COMPLETE` in `clinical_audit_logs`.
4. **Immutability Invariant:** Once completed, the consultation record is permanently locked against direct updates. All future clinical modifications must occur via addenda.

### 3.4 Non-Destructive Consultation Amendments (`add_amendment`)
1. **Trigger:** Doctor submits a clinical addendum (`POST /api/v1/consultations/{id}/amendments`).
2. **Preconditions:**
   - Consultation must be in `COMPLETED` status.
   - Caller must be the treating doctor.
   - `amendment_note` and `reason` are mandatory and cannot be empty.
3. **Persistence:**
   - Inserts a new record into `consultation_amendments` linked to `consultation` and `amended_by` (User).
   - The original `chief_complaint`, `examination_notes`, `diagnosis`, and `treatment_plan` remain untouched.
   - Logs `CONSULTATION_AMENDMENT` in `clinical_audit_logs`.

### 3.5 Electronic Prescription Lifecycle
```
[DRAFT] --------(issue_prescription)--------> [ISSUED] --------(cancel_prescription)--------> [CANCELLED]
   |                                              |
   |-- (update_prescription_draft)                |-- (generate_prescription_document)
   |-- (add/remove items)                         |-- (PDF download by Patient/Doctor)
```

1. **Drafting (`create_prescription_draft`):**
   - Linked to a `Consultation`. Restricted to treating doctor.
   - Generates collision-safe human-readable `prescription_number`: `RX-YYYYMMDD-<8-char-uuid>`.
   - Line items validated: `medication_name`, `dosage`, `frequency`, `duration`, `quantity` are required.
   - Status initialized to `DRAFT`.
2. **Updating Draft (`update_prescription_draft`):**
   - Permitted only while status is `DRAFT`.
   - Replaces line items and updates clinical instructions.
3. **Issuance (`issue_prescription`):**
   - Locked under `select_for_update()`.
   - Must contain at least one medication item.
   - Transitions `status = 'ISSUED'`, records `issued_at = timezone.now()`.
   - Idempotent: if already issued, returns existing record.
   - Triggers post-commit notification: `NotificationService.notify_prescription_available(p.id)`.
   - Logs `PRESCRIPTION_ISSUE`.
4. **Cancellation (`cancel_prescription`):**
   - Can cancel both `DRAFT` and `ISSUED` prescriptions.
   - Requires mandatory `cancellation_reason`.
   - Transitions `status = 'CANCELLED'`, records `cancelled_at` and `cancelled_by`.
   - Original records, line items, and document metadata remain preserved for audit.

### 3.6 Prescription PDF Generation & Streaming (`PrescriptionDocumentService`)
1. **Generation Trigger:** Invoked when doctor or patient requests document download (`/download`), or upon issuance.
2. **Prerequisites:** Prescription must be in `ISSUED` status. Drafts and cancelled prescriptions are strictly blocked from generating PDFs.
3. **Idempotent Reuse:**
   - If a `PrescriptionDocument` record already exists, the service reads the file from disk, verifies its SHA-256 hash against `file_checksum_sha256`, and verifies file size. If intact, it reuses the file without re-rendering.
   - If corrupted or missing, it regenerates the document under a row lock.
4. **Atomic Write Pipeline:**
   - Target directory structure: `<MEDICONNECT_DOCUMENT_ROOT>/YYYY/MM/<document_uuid>.pdf`.
   - Writes PDF to temporary file: `<document_uuid>.tmp.<random_hex>`.
   - Calculates SHA-256 hash and file size from disk.
   - Executes atomic filesystem replace: `os.replace(temp_path, final_path)`.
   - Sets secure permissions: `os.chmod(final_path, 0o600)`.
   - Inserts/updates `prescription_documents` table with checksum, size, UUID, and relative path.
5. **Streaming & Download Authorization:**
   - Caller must be either the owning patient or the prescribing doctor. Receptionists and Admins receive `403 Forbidden`.
   - Path traversal prevention: `resolve_safe_path()` strictly rejects absolute paths, `..` patterns, and paths escaping `MEDICONNECT_DOCUMENT_ROOT`.
   - Re-verifies SHA-256 checksum immediately before streaming. Returns HTTP `FileResponse` with `Cache-Control: private, no-store`.

### 3.7 Patient Medical History Portal (`get_patient_clinical_history`)
1. **Access:** Exposed at `/patient/history/`.
2. **Access Rules:** Owning patient or a doctor with an active/historical appointment relationship with that patient.
3. **Privacy Invariant:** Strictly filters `status = 'COMPLETED'` for consultations, and excludes `status = 'DRAFT'` for prescriptions. In-progress consultations are never exposed to patients.

### 3.8 Append-Only Clinical Audit Logging (`log_clinical_event`)
1. **Events Logged:** `CONSULTATION_START`, `CONSULTATION_UPDATE`, `CONSULTATION_COMPLETE`, `CONSULTATION_AMENDMENT`, `CONSULTATION_READ`, `PATIENT_HISTORY_READ`, `PRESCRIPTION_CREATE`, `PRESCRIPTION_UPDATE`, `PRESCRIPTION_ISSUE`, `PRESCRIPTION_CANCEL`, `PRESCRIPTION_READ`, `PRESCRIPTION_PDF_GENERATED`, `PRESCRIPTION_DOCUMENT_ACCESS_DENIED`, `PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED`.
2. **Data Sanitization:** Automatically redacts confidential medical content (`notes`, `diagnosis`, `examination`, `complaint`, `treatment`, `medicine`) to prevent clinical data leakage into search indices.
3. **Database Immortality:** Application-level `save()` and `delete()` methods raise `PermissionError`. MySQL triggers `trg_clinical_audit_no_update` and `trg_clinical_audit_no_delete` raise SQLSTATE 45000 on any UPDATE or DELETE statement.

---

## 4. Key Cross-Service Dependencies & Shared Assumptions

1. **Appointment Service Dependency:**
   - `consultations.appointment_id` is a 1:1 foreign key referencing `appointments.id`.
   - Workflow relies on reading `appointment.status`, `appointment.doctor_id`, `appointment.patient_id`, and `appointment.reason_for_visit`.
   - Starting a consultation updates `appointment.status = 'IN_PROGRESS'`. Completing a consultation updates `appointment.status = 'COMPLETED'`.
   - In the monolith, this status synchronization occurs inside a single `transaction.atomic()`.
2. **Patient & Provider Service Dependency:**
   - `consultations.doctor_id` references `doctor_profiles.id`.
   - `consultations.patient_id` references `patient_profiles.id`.
   - `prescriptions.doctor_id` references `doctor_profiles.id`.
   - `prescriptions.patient_id` references `patient_profiles.id`.
   - All references are configured with `on_delete=models.PROTECT`.
3. **Identity Service Dependency:**
   - `consultation_amendments.amended_by_id` references `users.id`.
   - `prescriptions.cancelled_by_id` references `users.id`.
   - `prescription_documents.generated_by_id` references `users.id`.
   - `clinical_audit_logs.actor_id` records `users.id`.
4. **Notification Service Integration:**
   - In the monolith, `NotificationService` creates in-app notifications via Django ORM. In microservices, this will be handled via asynchronous domain events.

---

## 5. Architectural Findings & Extraction Recommendations

1. **Service Boundary Isolation:** The Clinical Service will be extracted as a standalone FastAPI microservice running on **Port 8004**.
2. **Database Ownership (Transitional):** In the shared MySQL database, Clinical Service will authoritatively own the 6 tables: `consultations`, `consultation_amendments`, `prescriptions`, `prescription_items`, `prescription_documents`, `clinical_audit_logs`.
3. **Cross-Service Transaction Boundary (Critical Risk):**
   - In the monolith, completing a consultation synchronously updates `Appointment.status = 'COMPLETED'` in the same database transaction.
   - In microservices, Appointment Service owns the `appointments` table. Clinical Service must NEVER directly write to or update the `appointments` table under any circumstance.
   - *Cross-Service Communication:* Clinical Service must invoke Appointment Service's authenticated internal API (`POST /api/v1/internal/appointments/{id}/clinical-status`) to transition appointment status to `IN_PROGRESS` or `COMPLETED`.
   - *Reliability & Consistency:* Handled via idempotent retries and a transactional outbox table (`clinical_outbox_events`) to survive transient network or service failures.
4. **Document Storage Preservation:**
   - `PrescriptionDocumentService` writes directly to local filesystem storage at `MEDICONNECT_DOCUMENT_ROOT`.
   - To preserve access to existing prescription PDFs, the extracted service must configure the exact same root directory path or mount the shared volume.
5. **No Regressions in RBAC or Audit Immutability:**
   - The append-only nature of `clinical_audit_logs` and MySQL database triggers must be preserved without modification.

