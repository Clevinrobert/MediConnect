"""
Phase 4 Step 4C Tests:
Prescription PDF Generation, SHA-256 Checksum Integrity Verification,
Protected Local Filesystem Storage, Object-Level Authorization & Anti-IDOR,
and Atomic Document Management.
"""

import os
import uuid
import hashlib
import threading
from pathlib import Path
from datetime import date, time, timedelta
from unittest.mock import patch

import pytest
from fastapi_app.main import app
from django.conf import settings
from django.db import connection
from django.test import Client as DjangoTestClient
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.accounts.models import (
    User,
    Role,
    UserRole,
)
from apps.core.models import (
    DoctorProfile,
    PatientProfile,
    Appointment,
    Consultation,
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
    ClinicalAuditLog,
)
from shared.services.consultation_service import ConsultationService
from shared.services.prescription_service import PrescriptionService
from shared.services.prescription_document_service import PrescriptionDocumentService
from shared.permissions.rbac import RoleEnum


@pytest.fixture(autouse=True)
def isolated_document_storage(tmp_path):
    """Overrides MEDICONNECT_DOCUMENT_ROOT with an isolated test directory for each test."""
    orig_root = getattr(settings, "MEDICONNECT_DOCUMENT_ROOT", None)
    test_root = tmp_path / "test_protected_documents" / "prescriptions"
    test_root.mkdir(parents=True, exist_ok=True)
    settings.MEDICONNECT_DOCUMENT_ROOT = test_root
    yield test_root
    if orig_root:
        settings.MEDICONNECT_DOCUMENT_ROOT = orig_root


@pytest.fixture
def document_fixture():
    """Provides complete test hierarchy: 2 doctors, 2 patients, admin, receptionist, and appointments."""
    # Second Doctor (set is_active=False so other scheduling tests filtering is_active=True exclusively use dr_smith)
    u_dr2, _ = User.objects.get_or_create(username="doc_step4c_other", email="doc_other@mediconnect.org")
    doc_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    UserRole.objects.get_or_create(user=u_dr2, role=doc_role)
    dr2, _ = DoctorProfile.objects.get_or_create(
        user=u_dr2,
        defaults={"license_number": "DOC-STEP4C-222", "is_active": False}
    )
    if dr2.is_active:
        dr2.is_active = False
        dr2.save(update_fields=["is_active"])

    # First Doctor (use active seed doctor dr_smith)
    dr1 = DoctorProfile.objects.filter(user__username="dr_smith").first() or DoctorProfile.objects.filter(is_active=True).first()

    # Second Patient
    u_pat2, _ = User.objects.get_or_create(username="patient_step4c_other", email="pat_other@test.org")
    pat_role = Role.objects.get(role_name=RoleEnum.PATIENT.value)
    UserRole.objects.get_or_create(user=u_pat2, role=pat_role)
    pat2, _ = PatientProfile.objects.get_or_create(
        user=u_pat2,
        defaults={"gender": "F", "blood_group": "A+", "emergency_contact_phone": "+1999888777"}
    )

    # First Patient (guaranteed distinct from patient 2)
    pat1 = PatientProfile.objects.exclude(id=pat2.id).first()

    # Receptionist User
    u_rec, _ = User.objects.get_or_create(username="receptionist_step4c", email="rec_step4c@mediconnect.org")
    rec_role = Role.objects.get(role_name=RoleEnum.RECEPTIONIST.value)
    UserRole.objects.get_or_create(user=u_rec, role=rec_role)

    # Admin User
    u_adm, _ = User.objects.get_or_create(username="admin_step4c", email="admin_step4c@mediconnect.org")
    adm_role = Role.objects.get(role_name=RoleEnum.ADMIN.value)
    UserRole.objects.get_or_create(user=u_adm, role=adm_role)

    # Encounter 1: Dr 1 + Patient 1
    test_date = date.today() + timedelta(days=20)
    apt1 = Appointment.objects.create(
        patient=pat1,
        doctor=dr1,
        appointment_date=test_date,
        start_time=time(14, 0),
        end_time=time(14, 30),
        status="CONFIRMED",
        reason_for_visit="Hypertension and medication renewal."
    )
    cons1 = Consultation.objects.create(
        appointment=apt1,
        patient=pat1,
        doctor=dr1,
        status="COMPLETED",
        chief_complaint="Elevated systolic blood pressure readings at home.",
        examination_notes="BP 142/88 mmHg. Heart sounds regular. No peripheral edema.",
        diagnosis="Stage 1 Essential Hypertension (ICD-10 I10).",
        treatment_plan="Initiate Amlodipine 5mg daily. Low-sodium dietary regimen.",
        completed_at=timezone.now()
    )

    # Encounter 2: Dr 2 + Patient 2
    apt2 = Appointment.objects.create(
        patient=pat2,
        doctor=dr2,
        appointment_date=test_date,
        start_time=time(15, 0),
        end_time=time(15, 30),
        status="CONFIRMED",
        reason_for_visit="Seasonal allergic rhinitis."
    )
    cons2 = Consultation.objects.create(
        appointment=apt2,
        patient=pat2,
        doctor=dr2,
        status="COMPLETED",
        chief_complaint="Sneezing, nasal pruritus, watery eyes.",
        examination_notes="Pale turbinates with clear watery secretions.",
        diagnosis="Allergic Rhinitis (ICD-10 J30.9).",
        treatment_plan="Cetirizine 10mg daily as needed.",
        completed_at=timezone.now()
    )

    try:
        yield {
            "doctor1": dr1,
            "doctor2": dr2,
            "patient1": pat1,
            "patient2": pat2,
            "receptionist": u_rec,
            "admin": u_adm,
            "consultation1": cons1,
            "consultation2": cons2,
        }
    finally:
        from apps.core.models import (
            Prescription,
            PrescriptionItem,
            PrescriptionDocument,
        )
        p_ids = list(Prescription.objects.filter(consultation_id__in=[cons1.id, cons2.id]).values_list("id", flat=True))
        if p_ids:
            PrescriptionDocument.objects.filter(prescription_id__in=p_ids).delete()
            PrescriptionItem.objects.filter(prescription_id__in=p_ids).delete()
            Prescription.objects.filter(id__in=p_ids).delete()

        Consultation.objects.filter(id__in=[cons1.id, cons2.id]).delete()
        Appointment.objects.filter(id__in=[apt1.id, apt2.id]).delete()


# =============================================================================
# 1. PDF Generation Tests
# =============================================================================

def test_valid_issued_prescription_generates_readable_pdf(document_fixture):
    """Verifies that an issued prescription generates a valid, well-formed PDF with correct SHA-256."""
    dr = document_fixture["doctor1"]
    pat = document_fixture["patient1"]
    cons = document_fixture["consultation1"]

    # Create draft and issue it
    items = [
        {
            "medication_name": "Amlodipine Besylate",
            "strength": "5 mg",
            "dosage": "1 tablet",
            "route": "Oral",
            "frequency": "Once daily morning",
            "duration": "30 days",
            "quantity": "30 tablets",
            "instructions": "Take with or without food. Do not skip doses.",
        },
        {
            "medication_name": "Hydrochlorothiazide",
            "strength": "12.5 mg",
            "dosage": "1 tablet",
            "route": "Oral",
            "frequency": "Once daily morning",
            "duration": "30 days",
            "quantity": "30 tablets",
            "instructions": "Take in the morning with a full glass of water.",
        }
    ]
    rx_dict = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="Monitor blood pressure daily in the morning and record values.",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx_dict["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Generate PDF document
    doc_dict = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx_dict["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    assert doc_dict["prescription_id"] == rx_dict["id"]
    assert doc_dict["file_size_bytes"] > 0
    assert len(doc_dict["file_checksum_sha256"]) == 64  # Valid SHA-256 hex string

    # Verify physical file on disk
    file_path = PrescriptionDocumentService.resolve_safe_path(doc_dict["file_path"])
    assert file_path.exists()
    assert file_path.is_file()

    with open(file_path, "rb") as f:
        content = f.read()

    # Must be valid PDF format
    assert content.startswith(b"%PDF")
    # Verify calculated SHA-256 matches stored checksum
    calculated_hash = hashlib.sha256(content).hexdigest()
    assert calculated_hash == doc_dict["file_checksum_sha256"]
    assert len(content) == doc_dict["file_size_bytes"]


def test_multiple_medication_items_and_long_instructions_wrap_properly(document_fixture):
    """Verifies that large prescriptions with many items and verbose instructions paginate without error."""
    dr = document_fixture["doctor1"]
    cons = document_fixture["consultation1"]

    long_instruction = (
        "Take strictly after meals with plenty of fluids. Avoid operating heavy machinery or driving "
        "if dizziness or lightheadedness occurs. Consult attending physician immediately if severe cutaneous "
        "reactions, angioedema, or unexpected bronchospasms are observed. Store at controlled room temperature "
        "20°C to 25°C away from direct sunlight and excessive moisture."
    )

    items = []
    for i in range(1, 8):
        items.append({
            "medication_name": f"Clinical Formulation Drug #{i}",
            "strength": f"{i * 10} mg",
            "dosage": "1 capsule",
            "route": "Oral",
            "frequency": "Twice daily after meals",
            "duration": "14 days",
            "quantity": "28 capsules",
            "instructions": f"Item {i}: {long_instruction}",
        })

    rx_dict = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="Comprehensive polypharmacy evaluation. Strict adherence required.",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx_dict["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Document generation should successfully paginate and complete
    doc_dict = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx_dict["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert doc_dict["file_size_bytes"] > 5000  # Multi-item document generated


# =============================================================================
# 2. Prescription Status & Idempotency Tests
# =============================================================================

def test_draft_prescription_cannot_generate_pdf(document_fixture):
    """Ensures DRAFT prescriptions cannot generate PDF documents."""
    dr = document_fixture["doctor1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Test Medication",
        "dosage": "1 pill",
        "frequency": "Daily",
        "duration": "7 days",
        "quantity": "7 pills",
    }]
    rx_draft = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="Draft notes",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    with pytest.raises(ValueError, match="Cannot generate PDF document for a draft prescription"):
        PrescriptionDocumentService.generate_prescription_document(
            prescription_id=rx_draft["id"],
            requesting_user_id=dr.user.id,
            user_roles=[RoleEnum.DOCTOR.value]
        )


def test_cancelled_prescription_cannot_generate_pdf(document_fixture):
    """Ensures CANCELLED prescriptions cannot generate new PDF documents."""
    dr = document_fixture["doctor1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Test Medication",
        "dosage": "1 pill",
        "frequency": "Daily",
        "duration": "7 days",
        "quantity": "7 pills",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.cancel_prescription(
        prescription_id=rx["id"],
        reason="Contraindication detected.",
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    with pytest.raises(ValueError, match="Cannot generate PDF document for a cancelled prescription"):
        PrescriptionDocumentService.generate_prescription_document(
            prescription_id=rx["id"],
            requesting_user_id=dr.user.id,
            user_roles=[RoleEnum.DOCTOR.value]
        )


def test_existing_valid_document_is_reused_idempotently(document_fixture):
    """Ensures generating an already-generated document reuses the existing intact file without re-creation."""
    dr = document_fixture["doctor1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Lisinopril",
        "dosage": "10 mg",
        "frequency": "Daily",
        "duration": "30 days",
        "quantity": "30 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="Check BP",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc1 = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc2 = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Must reuse the same document record and UUID
    assert doc1["document_uuid"] == doc2["document_uuid"]
    assert doc1["file_checksum_sha256"] == doc2["file_checksum_sha256"]
    assert doc1["file_path"] == doc2["file_path"]


# =============================================================================
# 3. Cryptographic Integrity & Anti-Tampering Tests
# =============================================================================

def test_valid_document_download_succeeds(document_fixture):
    """Patient downloads valid issued prescription; passes integrity check."""
    dr = document_fixture["doctor1"]
    pat = document_fixture["patient1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Metformin HCl",
        "dosage": "500 mg",
        "frequency": "Twice daily",
        "duration": "30 days",
        "quantity": "60 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    client = DjangoTestClient()
    client.force_login(pat.user)

    response = client.get(f"/patient/prescriptions/{rx['id']}/download/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert "attachment" in response["Content-Disposition"]
    assert "no-store" in response["Cache-Control"]

    pdf_bytes = b"".join(response.streaming_content)
    assert pdf_bytes.startswith(b"%PDF")


def test_modified_pdf_on_disk_is_rejected_due_to_checksum_mismatch(document_fixture):
    """Tampering with bytes on disk causes immediate download failure."""
    dr = document_fixture["doctor1"]
    pat = document_fixture["patient1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Atorvastatin Calcium",
        "dosage": "20 mg",
        "frequency": "Nightly",
        "duration": "30 days",
        "quantity": "30 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc_info = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Tamper with file content on disk
    file_path = PrescriptionDocumentService.resolve_safe_path(doc_info["file_path"])
    with open(file_path, "ab") as f:
        f.write(b"\nMALICIOUS_TAMPERED_BYTES_DETECTED")

    # Attempt to download via service
    with pytest.raises(PermissionDenied, match="Document integrity verification failed"):
        PrescriptionDocumentService.get_document_for_download(
            prescription_id=rx["id"],
            requesting_user_id=pat.user.id,
            user_roles=[RoleEnum.PATIENT.value]
        )

    # Verify audit log captures integrity failure
    audit = ClinicalAuditLog.objects.filter(action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED").first()
    assert audit is not None
    assert audit.outcome == "FAILED"


def test_incorrect_stored_checksum_is_rejected(document_fixture):
    """If database checksum does not match disk file, download is blocked."""
    dr = document_fixture["doctor1"]
    pat = document_fixture["patient1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Levothyroxine",
        "dosage": "50 mcg",
        "frequency": "Daily",
        "duration": "30 days",
        "quantity": "30 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc_info = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Invalidate stored checksum in database
    p_doc = PrescriptionDocument.objects.get(id=doc_info["id"])
    p_doc.file_checksum_sha256 = "0" * 64
    p_doc.save()

    with pytest.raises(PermissionDenied, match="Document integrity verification failed"):
        PrescriptionDocumentService.get_document_for_download(
            prescription_id=rx["id"],
            requesting_user_id=pat.user.id,
            user_roles=[RoleEnum.PATIENT.value]
        )


def test_missing_file_on_disk_is_regenerated_safely(document_fixture):
    """An authorized download regenerates a missing PDF from the issued record."""
    dr = document_fixture["doctor1"]
    pat = document_fixture["patient1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Omeprazole",
        "dosage": "20 mg",
        "frequency": "Daily",
        "duration": "14 days",
        "quantity": "14 capsules",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc_info = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Delete file from disk
    file_path = PrescriptionDocumentService.resolve_safe_path(doc_info["file_path"])
    file_path.unlink()

    recovered = PrescriptionDocumentService.get_document_for_download(
        prescription_id=rx["id"],
        requesting_user_id=pat.user.id,
        user_roles=[RoleEnum.PATIENT.value]
    )
    assert recovered["file_path"].exists()
    assert recovered["file_path"].is_file()


# =============================================================================
# 4. Authorization & IDOR Protection Tests
# =============================================================================

def test_patient_cannot_download_another_patients_prescription(document_fixture):
    """Patient 2 attempting to download Patient 1's prescription is strictly blocked with HTTP 403."""
    dr1 = document_fixture["doctor1"]
    cons1 = document_fixture["consultation1"]
    pat2 = document_fixture["patient2"]

    items = [{
        "medication_name": "Sertraline",
        "dosage": "50 mg",
        "frequency": "Daily",
        "duration": "30 days",
        "quantity": "30 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons1.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Patient 2 logs in and attempts IDOR download
    client = DjangoTestClient()
    client.force_login(pat2.user)

    response = client.get(f"/patient/prescriptions/{rx['id']}/download/")
    assert response.status_code == 403

    # Check security audit log
    audit = ClinicalAuditLog.objects.filter(
        action="PRESCRIPTION_DOCUMENT_ACCESS_DENIED",
        actor_id=pat2.user.id
    ).first()
    assert audit is not None
    assert audit.outcome == "DENIED"


def test_doctor_cannot_download_unassigned_prescription(document_fixture):
    """Doctor 2 attempting to access Doctor 1's prescription document receives 403 Forbidden."""
    dr1 = document_fixture["doctor1"]
    dr2 = document_fixture["doctor2"]
    cons1 = document_fixture["consultation1"]

    items = [{
        "medication_name": "Losartan Potassium",
        "dosage": "50 mg",
        "frequency": "Daily",
        "duration": "30 days",
        "quantity": "30 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons1.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    client = DjangoTestClient()
    client.force_login(dr2.user)

    response = client.get(f"/doctor/prescriptions/{rx['id']}/download/")
    assert response.status_code == 403


def test_doctor_can_download_own_assigned_prescription(document_fixture):
    """Doctor 1 can download prescription document for their assigned consultation."""
    dr1 = document_fixture["doctor1"]
    cons1 = document_fixture["consultation1"]

    items = [{
        "medication_name": "Albuterol Inhaler",
        "dosage": "2 puffs",
        "frequency": "Every 4-6h prn",
        "duration": "30 days",
        "quantity": "1 inhaler",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons1.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    client = DjangoTestClient()
    client.force_login(dr1.user)

    response = client.get(f"/doctor/prescriptions/{rx['id']}/download/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"


def test_receptionist_and_admin_cannot_access_clinical_documents(document_fixture):
    """Receptionist and Administrator cannot download clinical prescription documents."""
    dr1 = document_fixture["doctor1"]
    cons1 = document_fixture["consultation1"]
    u_rec = document_fixture["receptionist"]
    u_adm = document_fixture["admin"]

    items = [{
        "medication_name": "Amoxicillin",
        "dosage": "500 mg",
        "frequency": "Three times daily",
        "duration": "7 days",
        "quantity": "21 capsules",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons1.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    client = DjangoTestClient()

    # Receptionist
    client.force_login(u_rec)
    res_rec = client.get(f"/patient/prescriptions/{rx['id']}/download/")
    assert res_rec.status_code in (302, 403)

    # Admin
    client.force_login(u_adm)
    res_adm = client.get(f"/patient/prescriptions/{rx['id']}/download/")
    assert res_adm.status_code in (302, 403)


def test_unauthenticated_user_redirected_to_login(document_fixture):
    """Unauthenticated access redirects to /login/."""
    client = DjangoTestClient()
    response = client.get("/patient/prescriptions/1/download/")
    assert response.status_code == 302
    assert "/login/" in response["Location"]


def test_invalid_prescription_id_returns_safe_error(document_fixture):
    """Non-existent prescription ID safely redirects or returns 404 without database leaks."""
    pat = document_fixture["patient1"]
    client = DjangoTestClient()
    client.force_login(pat.user)

    response = client.get("/patient/prescriptions/999999/download/")
    assert response.status_code in (302, 404)


# =============================================================================
# 5. Filesystem Security & Path Traversal Prevention
# =============================================================================

def test_path_traversal_attempts_are_rejected():
    """Verifies that relative paths attempting directory traversal raise PermissionDenied."""
    with pytest.raises(PermissionDenied, match="Path traversal detected"):
        PrescriptionDocumentService.resolve_safe_path("../../../etc/passwd")

    with pytest.raises(PermissionDenied, match="Path traversal detected"):
        PrescriptionDocumentService.resolve_safe_path("..\\..\\windows\\system32\\cmd.exe")

    with pytest.raises(PermissionDenied, match="Path traversal detected"):
        PrescriptionDocumentService.resolve_safe_path("/absolute/root/path")


def test_storage_paths_strictly_contained_in_document_root(document_fixture):
    """Confirms generated files reside strictly within MEDICONNECT_DOCUMENT_ROOT."""
    dr = document_fixture["doctor1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Cetirizine",
        "dosage": "10 mg",
        "frequency": "Daily",
        "duration": "10 days",
        "quantity": "10 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc_info = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc_root = PrescriptionDocumentService.get_document_root()
    resolved_file = PrescriptionDocumentService.resolve_safe_path(doc_info["file_path"])

    # Path must start with document root
    assert str(resolved_file).startswith(str(doc_root))


def test_failed_generation_cleans_up_temporary_file(document_fixture):
    """If PDF generation fails midway, temporary files are cleanly unlinked."""
    dr = document_fixture["doctor1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Gabapentin",
        "dosage": "300 mg",
        "frequency": "Nightly",
        "duration": "30 days",
        "quantity": "30 capsules",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    # Remove any auto-generated document so generation failure path can be tested cleanly
    PrescriptionDocument.objects.filter(prescription_id=rx["id"]).delete()

    doc_root = PrescriptionDocumentService.get_document_root()

    # Mock an error during PDF rendering
    with patch.object(PrescriptionDocumentService, "_render_prescription_pdf", side_effect=Exception("Disk full or I/O error")):
        with pytest.raises(RuntimeError, match="Failed to generate prescription PDF"):
            PrescriptionDocumentService.generate_prescription_document(
                prescription_id=rx["id"],
                requesting_user_id=dr.user.id,
                user_roles=[RoleEnum.DOCTOR.value]
            )

    # Verify no .tmp files exist in doc_root
    tmp_files = list(doc_root.glob("**/*.tmp.*"))
    assert len(tmp_files) == 0


# =============================================================================
# 6. Step 4D: Multi-Threaded Concurrency & Specific Size Integrity Tests
# =============================================================================

@pytest.mark.django_db(transaction=True)
def test_concurrent_pdf_generation_same_prescription(document_fixture):
    """
    Step 4D Hardening:
    Simulates two independent threads attempting to generate a PDF for the exact same
    ISSUED prescription simultaneously.
    Verifies that select_for_update() serializes both execution paths, both threads
    succeed, exactly one PrescriptionDocument record exists, exactly one PDF file is on disk,
    no temporary files linger, and the checksum is cryptographically valid.
    """
    dr1 = document_fixture["doctor1"]
    cons1 = document_fixture["consultation1"]

    items = [{
        "medication_name": "Concurrent Hydrochlorothiazide",
        "dosage": "25 mg",
        "frequency": "Daily",
        "duration": "30 days",
        "quantity": "30 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons1.id,
        clinical_notes="Concurrency stress verification",
        items=items,
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr1.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    barrier = threading.Barrier(2)
    thread_outcomes = []
    thread_exceptions = []

    def worker(worker_id):
        connection.close()  # Force dedicated thread-local MySQL connection
        try:
            barrier.wait(timeout=10)
            doc = PrescriptionDocumentService.generate_prescription_document(
                prescription_id=rx["id"],
                requesting_user_id=dr1.user.id,
                user_roles=[RoleEnum.DOCTOR.value]
            )
            thread_outcomes.append((worker_id, doc))
        except Exception as e:
            thread_exceptions.append((worker_id, e))
        finally:
            connection.close()

    t1 = threading.Thread(target=worker, args=(1,))
    t2 = threading.Thread(target=worker, args=(2,))

    t1.start()
    t2.start()

    t1.join(timeout=15)
    t2.join(timeout=15)

    # 1. No unhandled exceptions in either worker
    assert len(thread_exceptions) == 0, f"Worker exceptions encountered: {thread_exceptions}"
    assert len(thread_outcomes) == 2, f"Expected 2 outcomes, got {len(thread_outcomes)}"

    # 2. Both workers succeeded and returned the same document UUID and checksum
    doc1 = thread_outcomes[0][1]
    doc2 = thread_outcomes[1][1]
    assert doc1["document_uuid"] == doc2["document_uuid"]
    assert doc1["file_checksum_sha256"] == doc2["file_checksum_sha256"]

    # 3. Confirm exactly one PrescriptionDocument database record exists
    docs_in_db = PrescriptionDocument.objects.filter(prescription_id=rx["id"])
    assert docs_in_db.count() == 1
    db_doc = docs_in_db.first()

    # 4. Confirm exactly one physical PDF file exists on disk
    file_path = PrescriptionDocumentService.resolve_safe_path(db_doc.file_path)
    assert file_path.exists()
    assert file_path.is_file()

    # 5. Confirm physical file is readable and valid
    with open(file_path, "rb") as f:
        content = f.read()
    assert content.startswith(b"%PDF")
    assert hashlib.sha256(content).hexdigest() == db_doc.file_checksum_sha256
    assert len(content) == db_doc.file_size_bytes

    # 6. Confirm no temporary files remain in document root
    doc_root = PrescriptionDocumentService.get_document_root()
    tmp_files = list(doc_root.glob("**/*.tmp.*"))
    assert len(tmp_files) == 0


def test_file_size_mismatch_fails_integrity_verification_and_audits(document_fixture):
    """
    Step 4D Hardening:
    Verifies that if the database file_size_bytes does not match the actual file size
    (even if SHA-256 on disk happens to match), retrieval is denied and audited.
    """
    dr = document_fixture["doctor1"]
    pat = document_fixture["patient1"]
    cons = document_fixture["consultation1"]

    items = [{
        "medication_name": "Test Size Integrity Drug",
        "dosage": "100 mg",
        "frequency": "Daily",
        "duration": "14 days",
        "quantity": "14 tablets",
    }]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=cons.id,
        clinical_notes="Integrity test",
        items=items,
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    PrescriptionService.issue_prescription(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    doc_info = PrescriptionDocumentService.generate_prescription_document(
        prescription_id=rx["id"],
        requesting_user_id=dr.user.id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Mutate ONLY file_size_bytes in the database (leave physical file and sha256 identical)
    p_doc = PrescriptionDocument.objects.get(id=doc_info["id"])
    original_size = p_doc.file_size_bytes
    p_doc.file_size_bytes = original_size + 128
    p_doc.save(update_fields=["file_size_bytes"])

    # Attempt download via service: must raise PermissionDenied
    with pytest.raises(PermissionDenied, match="Document integrity verification failed"):
        PrescriptionDocumentService.get_document_for_download(
            prescription_id=rx["id"],
            requesting_user_id=pat.user.id,
            user_roles=[RoleEnum.PATIENT.value]
        )

    # Confirm audit log records failure with reason
    audit = ClinicalAuditLog.objects.filter(
        action="PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED",
        resource_id=str(doc_info["id"])
    ).order_by("-id").first()

    assert audit is not None
    assert audit.outcome == "FAILED"
    assert "size mismatch" in audit.metadata.get("reason", "")
