# MediConnect — Phase 6A: Clinical Service RBAC and Security Specification

**Document Reference:** `docs/architecture/CLINICAL_SERVICE_RBAC_AND_SECURITY.md`  
**Date:** November 23, 2026  
**Status:** **SPECIFICATION COMPLETE (READ-ONLY INSPECTION)**  
**Target Migration Phase:** Phase 6 (Clinical Service Extraction)  
**Author:** Lead Security Architect & Microservices Security Engineer  

---

## 1. Executive Summary

This document specifies the Role-Based Access Control (RBAC), object-level authorization (IDOR prevention), clinical data privacy sequestering, cryptographic document integrity, and immutable audit requirements for the **Clinical Service**.

In healthcare information systems, clinical encounter notes, diagnostic summaries, psychiatric/physical evaluations, and pharmaceutical prescriptions represent protected health information (PHI) subject to statutory compliance standards (e.g. HIPAA Security & Privacy Rules, GDPR Health Data Regulations). The MediConnect architecture enforces strict segregation between administrative/operational workflows and clinical workflows.

---

## 2. Core RBAC Permission Matrix

The application defines four distinct user roles: `PATIENT`, `DOCTOR`, `RECEPTIONIST`, and `ADMIN`.

```
+-----------------------------------------------------------------------------------------------------------------+
|                                        CLINICAL RBAC PERMISSION MATRIX                                          |
+----------------------------------------+--------------+--------------+------------------+-----------------------+
| Operation / Endpoint                   | PATIENT      | DOCTOR       | RECEPTIONIST     | ADMIN                 |
+----------------------------------------+--------------+--------------+------------------+-----------------------+
| Start Consultation                     | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Save Consultation Draft                | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Complete Consultation                  | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Append Consultation Amendment          | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| View Consultation Details              | ALLOWED (2)  | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| View Patient Medical History           | ALLOWED (3)  | ALLOWED (4)  | DENIED (403)     | DENIED (403)          |
| Create Prescription Draft              | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Update Prescription Draft              | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Issue Prescription                     | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Cancel Prescription                    | DENIED (403) | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| List Prescriptions                     | ALLOWED (3)  | ALLOWED (5)  | DENIED (403)     | DENIED (403)          |
| View Prescription Details              | ALLOWED (2)  | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| Download Prescription PDF              | ALLOWED (2)  | ALLOWED (1)  | DENIED (403)     | DENIED (403)          |
| View Clinical Audit Logs               | DENIED (403) | DENIED (403) | DENIED (403)     | ALLOWED (Admin Only)  |
+----------------------------------------+--------------+--------------+------------------+-----------------------+
```

### Explanatory Footnotes:
- **(1) Assigned Doctor Only:** Permitted strictly if `consultation.doctor.user_id == requesting_user_id`. Doctors cannot access or modify consultations assigned to other physicians.
- **(2) Owning Patient & Completed Encounters Only:** Permitted strictly if `consultation.patient.user_id == requesting_user_id` AND `consultation.status == 'COMPLETED'`. In-progress consultations and draft prescriptions are sequestered from patients.
- **(3) Patient Self-History:** Patients view only their own records; drafts are excluded.
- **(4) Treating Doctor Care Relationship:** Doctors can only view a patient's historical records if an active or historical appointment relationship exists between that doctor and patient.
- **(5) Authored Prescriptions:** Doctors view prescriptions authored by them.

---

## 3. Clinical Privacy Boundaries & Data Sequestering

### 3.1 Total Sequestering from Receptionists & Administrators
A critical architectural invariant in MediConnect is that **operational staff (Receptionists) and system administrators (Admins) must never have access to sensitive clinical health data**:
- Receptionists manage appointments, schedules, and administrative demographics. They are strictly prohibited from viewing consultation notes, diagnoses, treatment plans, prescriptions, or medical history.
- Administrators oversee system health, users, and audit logs. They are strictly prohibited from viewing raw clinical notes or downloading prescriptions.
- In `backend/fastapi_app/api/v1/admin_appointments.py` (lines 77, 103):
  `admin_get_appointment_detail` strictly sets `reason_for_visit = None` and sequesters consultation diagnosis and notes.

### 3.2 Patient Draft Inaccessibility Boundary
Patients are legally entitled to access completed, finalized medical records and issued prescriptions. However:
- An in-progress consultation (`status = 'IN_PROGRESS'`) is an incomplete clinical work-in-progress. If a patient attempts to access an in-progress consultation, the system logs an audit denial event and returns:
  `HTTP 403 Forbidden: In-progress clinical consultations cannot be viewed by patients.`
- A draft prescription (`status = 'DRAFT'`) has not been clinically validated. If a patient attempts to view or download a draft prescription, the system returns:
  `HTTP 403 Forbidden: Draft prescriptions cannot be viewed by patients.`

---

## 4. Object-Level Authorization (IDOR Defense)

Insecure Direct Object Reference (IDOR) vulnerabilities occur when a caller queries an entity by ID without verifying record ownership.

### 4.1 Consultation Object-Level Verification
In `ConsultationService.get_consultation`:
```python
is_patient = (consultation.patient.user_id == requesting_user_id)
is_doctor = (consultation.doctor.user_id == requesting_user_id)

if not (is_patient or is_doctor):
    ClinicalAuditService.log_clinical_event(
        action="CONSULTATION_READ",
        resource_type="Consultation",
        resource_id=str(consultation_id),
        actor_id=requesting_user_id,
        outcome="DENIED",
        metadata={"reason": "User is neither the patient nor the treating doctor"}
    )
    raise PermissionDenied("Access Denied: You do not have permission to view this clinical consultation.")
```

### 4.2 Cross-Doctor Patient History Access
In `ConsultationService.get_patient_clinical_history`:
A doctor cannot arbitrarily browse the medical history of any patient in the hospital. The doctor must possess an active care relationship:
```python
is_treating_doctor = (
    "DOCTOR" in user_roles and
    Appointment.objects.filter(doctor__user_id=requesting_user_id, patient_id=patient_id).exists()
)
```
If no appointment exists between the doctor and the patient, access to the patient's historical records is denied and audited.

---

## 5. Append-Only Clinical Audit Logging & Redaction

### 5.1 Immutable Audit Log Pipeline
All clinical read, write, update, and download operations must be recorded in `clinical_audit_logs`.
- Application models block modifications: `save()` and `delete()` raise `PermissionError`.
- Database engine blocks modifications: MySQL triggers `trg_clinical_audit_no_update` and `trg_clinical_audit_no_delete` raise SQLSTATE 45000.

### 5.2 Confidential Content Redaction
To prevent sensitive clinical details from being exposed to administrative staff reviewing audit trails, `ClinicalAuditService.log_clinical_event` automatically sanitizes metadata:
```python
for k, v in metadata.items():
    if k.lower() in ["note", "notes", "diagnosis", "examination", "complaint", "treatment", "medicine", "instructions"]:
        clean_metadata[k] = "[REDACTED_CONFIDENTIAL_CLINICAL_CONTENT]"
```
This ensures diagnostic information and drug regimens never leak into audit logs.

---

## 6. Prescription Document Security Architecture

### 6.1 Path Traversal Prevention
`PrescriptionDocumentService.resolve_safe_path` enforces strict path containment:
1. Rejects relative paths containing `..` or leading slashes.
2. Resolves path against `MEDICONNECT_DOCUMENT_ROOT`.
3. Verifies `target_path.relative_to(doc_root)`. If outside, raises `PermissionDenied`.

### 6.2 Cryptographic SHA-256 Integrity Verification
1. **Upon Generation:** SHA-256 hash is computed directly from disk:
   `sha256 = hashlib.sha256(open(file, 'rb').read()).hexdigest()`
   Stored in `prescription_documents.file_checksum_sha256` alongside `file_size_bytes`.
2. **Upon Download:** Before returning the file to a client:
   The service reads the file from disk, recalculates the SHA-256 hash, and verifies it against the database record. If a hash mismatch or size discrepancy is detected:
   - File streaming is aborted.
   - `PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED` event is logged to the audit table.
   - Raises `FileNotFoundError("Prescription document file is unavailable.")`.

### 6.3 Secure Storage & Streaming Headers
- Atomic file write: PDFs are rendered to a temporary file (`uuid.tmp.hex`) and moved via `os.replace` to prevent partial reads by concurrent threads.
- File permissions: Files are chmodded to `0o600` (read/write for service owner only).
- Response headers:
  ```http
  Cache-Control: private, no-cache, no-store, must-revalidate
  Pragma: no-cache
  Expires: 0
  Content-Disposition: attachment; filename="Rx-20261123-1A2B3C4D.pdf"
  ```

