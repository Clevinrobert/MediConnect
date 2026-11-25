"""
Phase 4 Step 4A Tests:
Doctor Consultation Workspace UI, Doctor Dashboard Integration,
Server-Side Authorization, Clinical Documentation, Prescription Drafting,
Non-Destructive Amendments, and Anti-IDOR Security Protections.
"""

from datetime import date, time, timedelta
import pytest
from django.test import Client as DjangoTestClient
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from fastapi_app.main import app  # Ensures Django & FastAPI initialization
from apps.accounts.models import User, Role
from apps.core.models import (
    DoctorProfile,
    PatientProfile,
    Appointment,
    Consultation,
    ConsultationAmendment,
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
)
from shared.permissions.rbac import RoleEnum


@pytest.fixture
def workspace_fixture():
    """Provides seed doctors, patient, and test appointment for workspace testing."""
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    pat = PatientProfile.objects.get(user__username="patient_john")

    # Second distinct doctor to test IDOR and isolation
    u_other, _ = User.objects.get_or_create(username="workspace_other_dr", email="workspace_other_dr@test.org")
    doc_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    u_other.roles.add(doc_role)
    dr_other, _ = DoctorProfile.objects.get_or_create(user=u_other, license_number="WS-OTHER-999")

    # Standard seed users
    patient_user = pat.user
    admin_user = User.objects.filter(username="admin").first()
    receptionist_user = User.objects.filter(username="receptionist_mary").first()

    # Create fresh test appointment for dr
    test_date = date.today() + timedelta(days=1)
    apt = Appointment.objects.create(
        patient=pat,
        doctor=dr,
        appointment_date=test_date,
        start_time=time(11, 0),
        end_time=time(11, 30),
        status="CONFIRMED",
        reason_for_visit="Persistent migraine and visual auras."
    )

    yield {
        "doctor": dr,
        "doctor_user": dr.user,
        "other_doctor": dr_other,
        "other_doctor_user": u_other,
        "patient": pat,
        "patient_user": patient_user,
        "admin_user": admin_user,
        "receptionist_user": receptionist_user,
        "appointment": apt,
    }

    # Teardown in leaf-to-root order to respect models.PROTECT
    consultation = Consultation.objects.filter(appointment_id=apt.id).first()
    if consultation:
        for rx in Prescription.objects.filter(consultation=consultation):
            PrescriptionDocument.objects.filter(prescription=rx).delete()
            PrescriptionItem.objects.filter(prescription=rx).delete()
            rx.delete()
        ConsultationAmendment.objects.filter(consultation=consultation).delete()
        consultation.delete()
    Appointment.objects.filter(id=apt.id).delete()


# -----------------------------------------------------------------------------
# 1. Access Control & IDOR Security Tests
# -----------------------------------------------------------------------------

def test_assigned_doctor_can_access_workspace(workspace_fixture):
    """Assigned doctor can successfully access the consultation workspace."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    response = client.get(f"/doctor/consultation/{apt.id}/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Clinical Consultation Workspace" in content
    assert workspace_fixture["patient_user"].username in content
    assert "Ready to Begin Consultation Encounter" in content


def test_unassigned_doctor_access_is_denied(workspace_fixture):
    """A doctor attempting to access an appointment assigned to another physician is denied (403 IDOR)."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["other_doctor_user"])

    apt = workspace_fixture["appointment"]
    response = client.get(f"/doctor/consultation/{apt.id}/")
    assert response.status_code == 403


def test_non_doctor_roles_are_denied_access(workspace_fixture):
    """Patients, receptionists, and administrators are strictly forbidden from the doctor workspace."""
    client = DjangoTestClient()
    apt = workspace_fixture["appointment"]

    # 1. Patient attempt -> 302 Redirected with Access Denied message
    client.force_login(workspace_fixture["patient_user"])
    res_pat = client.get(f"/doctor/consultation/{apt.id}/")
    assert res_pat.status_code in (302, 403)

    # 2. Receptionist attempt -> 302 Redirected
    if workspace_fixture["receptionist_user"]:
        client.force_login(workspace_fixture["receptionist_user"])
        res_rec = client.get(f"/doctor/consultation/{apt.id}/")
        assert res_rec.status_code in (302, 403)

    # 3. Administrator attempt -> 403 Forbidden (clinical privacy preserved against admin)
    if workspace_fixture["admin_user"]:
        client.force_login(workspace_fixture["admin_user"])
        res_adm = client.get(f"/doctor/consultation/{apt.id}/")
        assert res_adm.status_code in (302, 403)


def test_cancelled_appointment_blocks_consultation(workspace_fixture):
    """Cancelled appointments cannot be consulted upon."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    apt.status = "CANCELLED"
    apt.save()

    response = client.get(f"/doctor/consultation/{apt.id}/", follow=True)
    assert response.status_code == 200
    # Should redirect to doctor dashboard with informative message
    content = response.content.decode("utf-8")
    assert "Doctor Consultation Dashboard" in content or "Doctor Portal" in content


# -----------------------------------------------------------------------------
# 2. Consultation Lifecycle Tests
# -----------------------------------------------------------------------------

def test_start_consultation_encounter_idempotency(workspace_fixture):
    """Starting an encounter transitions status to IN_PROGRESS and is idempotent."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]

    # 1. Start consultation via POST action='start'
    response = client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"}, follow=True)
    assert response.status_code == 200

    # Verify consultation record was created and appointment updated
    consultation = Consultation.objects.get(appointment_id=apt.id)
    assert consultation.status == "IN_PROGRESS"
    apt.refresh_from_db()
    assert apt.status == "IN_PROGRESS"

    content = response.content.decode("utf-8")
    assert "Consultation In Progress" in content
    assert "Clinical Documentation" in content

    # 2. Idempotent repeat call: should not crash or create duplicate
    response2 = client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"}, follow=True)
    assert response2.status_code == 200
    assert Consultation.objects.filter(appointment_id=apt.id).count() == 1


def test_save_consultation_draft_documentation(workspace_fixture):
    """Doctor can save draft clinical documentation while consultation is IN_PROGRESS."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    # Start consultation first
    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Save draft notes
    payload = {
        "action": "save_consultation_draft",
        "chief_complaint": "Severe throbbing unilateral headache with photophobia.",
        "examination_notes": "BP: 120/80 mmHg, HR: 72 bpm. Cranial nerves intact. No focal deficit.",
        "diagnosis": "Migraine with typical aura (G43.1)",
        "treatment_plan": "Rest in quiet darkened room. Hydration. Initiate triptan therapy."
    }
    response = client.post(f"/doctor/consultation/{apt.id}/", payload, follow=True)
    assert response.status_code == 200

    consultation = Consultation.objects.get(appointment_id=apt.id)
    assert "Severe throbbing unilateral headache" in consultation.chief_complaint
    assert "Migraine with typical aura" in consultation.diagnosis
    assert "Cranial nerves intact" in consultation.examination_notes
    assert "Initiate triptan therapy" in consultation.treatment_plan
    assert consultation.status == "IN_PROGRESS"


def test_complete_consultation_locks_documentation(workspace_fixture):
    """Completing a consultation sets status to COMPLETED and renders documentation read-only."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Complete consultation
    payload = {
        "action": "complete_consultation",
        "chief_complaint": "Resolved migraine encounter.",
        "examination_notes": "Vital signs normal.",
        "diagnosis": "Acute Migraine",
        "treatment_plan": "Follow-up in 4 weeks."
    }
    response = client.post(f"/doctor/consultation/{apt.id}/", payload, follow=True)
    assert response.status_code == 200

    consultation = Consultation.objects.get(appointment_id=apt.id)
    assert consultation.status == "COMPLETED"
    assert consultation.completed_at is not None
    apt.refresh_from_db()
    assert apt.status == "COMPLETED"

    content = response.content.decode("utf-8")
    assert "Consultation Completed" in content
    assert "Finalized Consultation Documentation (Read-Only)" in content

    # Attempting to save draft on completed consultation must fail
    res_overwrite = client.post(
        f"/doctor/consultation/{apt.id}/",
        {"action": "save_consultation_draft", "diagnosis": "Tampered Diagnosis"},
        follow=True
    )
    assert res_overwrite.status_code == 200
    consultation.refresh_from_db()
    assert consultation.diagnosis == "Acute Migraine"  # Original not overwritten


def test_consultation_amendments_workflow(workspace_fixture):
    """Authorized doctor can append auditable amendments to a completed consultation."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})
    client.post(f"/doctor/consultation/{apt.id}/", {
        "action": "complete_consultation",
        "chief_complaint": "Initial diagnosis notes",
        "diagnosis": "Tension headache",
    })

    # Add clinical amendment
    amend_payload = {
        "action": "add_amendment",
        "reason": "Diagnostic Clarification",
        "amendment_note": "Patient called back stating visual aura preceded pain; refined diagnosis to migraine.",
    }
    response = client.post(f"/doctor/consultation/{apt.id}/", amend_payload, follow=True)
    assert response.status_code == 200

    # Verify amendment record created
    consultation = Consultation.objects.get(appointment_id=apt.id)
    amendment = consultation.amendments.first()
    assert amendment is not None
    assert amendment.reason == "Diagnostic Clarification"
    assert "refined diagnosis to migraine" in amendment.amendment_note
    assert amendment.amended_by == workspace_fixture["doctor_user"]

    # Verify original consultation data was NOT overwritten
    assert consultation.diagnosis == "Tension headache"

    # Verify amendment appears on UI
    content = response.content.decode("utf-8")
    assert "Clinical Addenda &amp; Amendments" in content or "Clinical Addenda & Amendments" in content
    assert "Diagnostic Clarification" in content
    assert "refined diagnosis to migraine" in content


# -----------------------------------------------------------------------------
# 3. Prescription Drafting & Issuance Tests
# -----------------------------------------------------------------------------

def test_prescription_drafting_and_dynamic_items(workspace_fixture):
    """Doctor can draft a prescription with multiple medication items from the workspace."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Post prescription draft with 2 items
    payload = {
        "action": "save_prescription_draft",
        "clinical_notes": "Take medications with food. Avoid dairy products with antibiotic.",
        "medication_name[]": ["Amoxicillin", "Paracetamol"],
        "strength[]": ["500mg", "500mg"],
        "dosage[]": ["1 capsule", "1 tablet"],
        "route[]": ["Oral", "Oral"],
        "frequency[]": ["TDS (3x daily)", "QDS (4x daily PRN)"],
        "duration[]": ["7 days", "3 days"],
        "quantity[]": ["21 capsules", "12 tablets"],
        "instructions[]": ["After meals", "For pain/fever"],
    }
    response = client.post(f"/doctor/consultation/{apt.id}/", payload, follow=True)
    assert response.status_code == 200

    consultation = Consultation.objects.get(appointment_id=apt.id)
    rx = consultation.prescriptions.filter(status="DRAFT").first()
    assert rx is not None
    assert rx.status == "DRAFT"
    assert rx.items.count() == 2
    assert "Amoxicillin" in [item.medication_name for item in rx.items.all()]
    assert "Paracetamol" in [item.medication_name for item in rx.items.all()]


def test_prescription_issuance_and_locking(workspace_fixture):
    """Issuing a prescription transitions it to ISSUED and renders it official."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    apt = workspace_fixture["appointment"]
    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Issue prescription directly
    payload = {
        "action": "issue_prescription",
        "clinical_notes": "Official prescription notes.",
        "medication_name[]": ["Sumatriptan"],
        "strength[]": ["50mg"],
        "dosage[]": ["1 tablet"],
        "route[]": ["Oral"],
        "frequency[]": ["At onset of aura"],
        "duration[]": ["Single dose"],
        "quantity[]": ["6 tablets"],
        "instructions[]": ["Repeat in 2 hours if headache recurs"],
    }
    response = client.post(f"/doctor/consultation/{apt.id}/", payload, follow=True)
    assert response.status_code == 200

    consultation = Consultation.objects.get(appointment_id=apt.id)
    rx = consultation.prescriptions.filter(status="ISSUED").first()
    assert rx is not None
    assert rx.status == "ISSUED"
    assert rx.issued_at is not None
    assert rx.items.count() == 1
    assert rx.items.first().medication_name == "Sumatriptan"

    content = response.content.decode("utf-8")
    assert "ISSUED &amp; LOCKED" in content or "ISSUED & LOCKED" in content
    assert rx.prescription_number in content


def test_doctor_dashboard_appointment_groupings(workspace_fixture):
    """Doctor dashboard accurately categorizes appointments into appropriate triage sections."""
    client = DjangoTestClient()
    client.force_login(workspace_fixture["doctor_user"])

    response = client.get("/doctor/dashboard/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Doctor Consultation Dashboard" in content
    assert "Active &amp; Eligible Consultations" in content or "Active & Eligible Consultations" in content
    assert "Today's Complete Schedule" in content
    assert "Upcoming Consultations" in content
    assert "Recent Completed Clinical Records" in content
