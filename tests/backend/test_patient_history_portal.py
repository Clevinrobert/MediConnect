"""
Phase 4 Step 4B Tests:
Patient Medical History & Consultation Records Portal,
Issued Prescription Oversight, Clinical Privacy Boundaries,
Pagination, and Anti-IDOR Protections.
"""

from datetime import date, time, timedelta
import pytest
from django.test import Client as DjangoTestClient
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from fastapi_app.main import app
from apps.accounts.models import User, Role
from apps.core.models import (
    DoctorProfile,
    PatientProfile,
    Appointment,
    Consultation,
    ConsultationAmendment,
    Prescription,
    PrescriptionItem,
)
from shared.services.consultation_service import ConsultationService
from shared.services.prescription_service import PrescriptionService
from shared.permissions.rbac import RoleEnum


@pytest.fixture
def patient_portal_fixture():
    """Provides seed patient, second patient (for IDOR tests), doctor, and clinical test encounters."""
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    pat1 = PatientProfile.objects.get(user__username="patient_john")

    # Create distinct second patient for cross-patient IDOR testing
    u_other_pat, _ = User.objects.get_or_create(
        username="other_patient_tester",
        email="other_pat@test.org"
    )
    pat_role = Role.objects.get(role_name=RoleEnum.PATIENT.value)
    u_other_pat.roles.add(pat_role)
    pat2, _ = PatientProfile.objects.get_or_create(
        user=u_other_pat,
        defaults={"gender": "M", "blood_group": "B+"}
    )

    # Completed appointment & consultation for Patient 1
    past_date = date.today() - timedelta(days=2)
    apt_completed = Appointment.objects.create(
        patient=pat1,
        doctor=dr,
        appointment_date=past_date,
        start_time=time(9, 0),
        end_time=time(9, 30),
        status="COMPLETED",
        reason_for_visit="Severe migraine headache."
    )
    consultation_completed = Consultation.objects.create(
        appointment=apt_completed,
        patient=pat1,
        doctor=dr,
        status="COMPLETED",
        chief_complaint="Throbbing temporal headache with nausea.",
        examination_notes="BP 118/76 mmHg. Neurological screen normal.",
        diagnosis="Migraine without aura (G43.0)",
        treatment_plan="Sumatriptan 50mg PRN. Adequate sleep hygiene.",
        completed_at=timezone.now()
    )

    # Add clinical amendment to completed consultation
    amendment = ConsultationAmendment.objects.create(
        consultation=consultation_completed,
        amended_by=dr.user,
        reason="Follow-up diagnostic clarification",
        amendment_note="Patient reports nausea improved after antiemetic."
    )

    # Issued prescription for Patient 1 on completed consultation
    rx_issued = Prescription.objects.create(
        consultation=consultation_completed,
        patient=pat1,
        doctor=dr,
        prescription_number="RX-TEST-ISSUED-001",
        status="ISSUED",
        clinical_notes="Take at immediate headache onset.",
        issued_at=timezone.now()
    )
    PrescriptionItem.objects.create(
        prescription=rx_issued,
        medication_name="Sumatriptan",
        strength="50mg",
        dosage="1 tablet",
        route="Oral",
        frequency="PRN at onset",
        duration="3 days",
        quantity="6 tablets",
        instructions="Max 2 tablets in 24 hours."
    )

    # Cancelled prescription for Patient 1
    rx_cancelled = Prescription.objects.create(
        consultation=consultation_completed,
        patient=pat1,
        doctor=dr,
        prescription_number="RX-TEST-CANCEL-002",
        status="CANCELLED",
        cancellation_reason="Replaced by alternative triptan",
        cancelled_at=timezone.now()
    )
    PrescriptionItem.objects.create(
        prescription=rx_cancelled,
        medication_name="Zolmitriptan",
        strength="2.5mg",
        dosage="1 tablet",
        route="Oral",
        frequency="PRN",
        duration="3 days",
        quantity="4 tablets",
        instructions="Discontinued."
    )

    # Active in-progress consultation for Patient 1 (must be hidden from patient history)
    apt_in_progress = Appointment.objects.create(
        patient=pat1,
        doctor=dr,
        appointment_date=date.today(),
        start_time=time(14, 0),
        end_time=time(14, 30),
        status="IN_PROGRESS",
        reason_for_visit="Routine cardiac checkup."
    )
    consultation_in_progress = Consultation.objects.create(
        appointment=apt_in_progress,
        patient=pat1,
        doctor=dr,
        status="IN_PROGRESS",
        chief_complaint="Occasional chest tightness.",
        examination_notes="ECG normal sinus rhythm.",
        diagnosis="Unspecified chest pain",
        treatment_plan="Pending stress test results."
    )

    # Draft prescription for Patient 1 (must never be visible to patient)
    rx_draft = Prescription.objects.create(
        consultation=consultation_in_progress,
        patient=pat1,
        doctor=dr,
        prescription_number="RX-TEST-DRAFT-003",
        status="DRAFT",
        clinical_notes="Draft instructions"
    )
    PrescriptionItem.objects.create(
        prescription=rx_draft,
        medication_name="Aspirin",
        dosage="81mg",
        frequency="Once daily",
        duration="30 days",
        quantity="30 tablets"
    )

    # Completed consultation for Patient 2 (cross-patient isolation check)
    apt_pat2 = Appointment.objects.create(
        patient=pat2,
        doctor=dr,
        appointment_date=past_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
        status="COMPLETED",
        reason_for_visit="Confidential gastroenterology review."
    )
    consultation_pat2 = Consultation.objects.create(
        appointment=apt_pat2,
        patient=pat2,
        doctor=dr,
        status="COMPLETED",
        chief_complaint="Confidential epigastric pain.",
        diagnosis="Gastritis",
        treatment_plan="Omeprazole therapy.",
        completed_at=timezone.now()
    )

    yield {
        "doctor": dr,
        "doctor_user": dr.user,
        "patient1": pat1,
        "patient1_user": pat1.user,
        "patient2": pat2,
        "patient2_user": u_other_pat,
        "consultation_completed": consultation_completed,
        "consultation_in_progress": consultation_in_progress,
        "consultation_pat2": consultation_pat2,
        "rx_issued": rx_issued,
        "rx_cancelled": rx_cancelled,
        "rx_draft": rx_draft,
        "appointment_completed": apt_completed,
        "appointment_in_progress": apt_in_progress,
        "appointment_pat2": apt_pat2,
    }

    # Teardown in leaf-to-root order to respect models.PROTECT
    PrescriptionItem.objects.filter(prescription__in=[rx_issued, rx_cancelled, rx_draft]).delete()
    Prescription.objects.filter(id__in=[rx_issued.id, rx_cancelled.id, rx_draft.id]).delete()
    ConsultationAmendment.objects.filter(consultation__in=[consultation_completed, consultation_in_progress, consultation_pat2]).delete()
    Consultation.objects.filter(id__in=[consultation_completed.id, consultation_in_progress.id, consultation_pat2.id]).delete()
    Appointment.objects.filter(id__in=[apt_completed.id, apt_in_progress.id, apt_pat2.id]).delete()


# -----------------------------------------------------------------------------
# 1. Patient Medical History Tests
# -----------------------------------------------------------------------------

def test_patient_can_view_own_completed_consultations(patient_portal_fixture):
    """Patient can view their own completed consultations with diagnosis, treatment plan, and doctor info."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/history/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "My Medical Records &amp; Consultation History" in content or "My Medical Records & Consultation History" in content
    assert "Migraine without aura" in content
    assert "Sumatriptan 50mg PRN" in content
    assert f"Dr. {patient_portal_fixture['doctor_user'].username}" in content


def test_in_progress_consultations_excluded_from_history(patient_portal_fixture):
    """Active in-progress and draft consultations are strictly excluded from patient history."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/history/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")

    # In-progress consultation clinical notes must not leak
    assert "Unspecified chest pain" not in content
    assert "Occasional chest tightness" not in content
    assert "Pending stress test results" not in content


def test_cross_patient_history_isolation(patient_portal_fixture):
    """Patient 1 cannot see Patient 2's completed consultations on their history page."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/history/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")

    # Patient 2's private clinical diagnosis must not leak to Patient 1
    assert "Confidential epigastric pain" not in content
    assert "Gastritis" not in content


def test_amendments_display_separately_in_history(patient_portal_fixture):
    """Clinical amendments are rendered separately from original notes with timestamps and author."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/history/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Clinical Amendments / Official Addenda" in content
    assert "Follow-up diagnostic clarification" in content
    assert "Patient reports nausea improved after antiemetic" in content


# -----------------------------------------------------------------------------
# 2. Consultation Detail View & Anti-IDOR Tests
# -----------------------------------------------------------------------------

def test_patient_can_open_own_completed_consultation_details(patient_portal_fixture):
    """Patient can open an individual completed consultation and view full details."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    c_id = patient_portal_fixture["consultation_completed"].id
    response = client.get(f"/patient/consultation/{c_id}/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert f"Clinical Consultation Record #{c_id}" in content
    assert "Migraine without aura" in content
    assert "Sumatriptan 50mg PRN" in content
    assert "Finalized &amp; Locked" in content or "Finalized & Locked" in content
    assert "RX-TEST-ISSUED-001" in content


def test_patient_cannot_open_another_patients_consultation(patient_portal_fixture):
    """Attempting to access another patient's consultation via URL manipulation returns 403 Forbidden."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    # Try accessing Patient 2's consultation
    c2_id = patient_portal_fixture["consultation_pat2"].id
    response = client.get(f"/patient/consultation/{c2_id}/")
    assert response.status_code == 403


def test_patient_cannot_open_in_progress_consultation(patient_portal_fixture):
    """Attempting to open an in-progress consultation returns 403 Forbidden."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    c_in_progress_id = patient_portal_fixture["consultation_in_progress"].id
    response = client.get(f"/patient/consultation/{c_in_progress_id}/")
    assert response.status_code == 403


def test_invalid_consultation_id_returns_404(patient_portal_fixture):
    """Querying a non-existent consultation returns HTTP 404 without leaking internal errors."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/consultation/999999/")
    assert response.status_code == 404


# -----------------------------------------------------------------------------
# 3. Patient Prescriptions Portal Tests
# -----------------------------------------------------------------------------

def test_patient_can_view_own_issued_prescriptions(patient_portal_fixture):
    """Patient can view active issued prescriptions and their medication line-items."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/prescriptions/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "My Electronic Prescriptions" in content
    assert "RX-TEST-ISSUED-001" in content
    assert "Sumatriptan" in content
    assert "ISSUED &amp; ACTIVE" in content or "ISSUED & ACTIVE" in content
    assert "Take at immediate headache onset" in content


def test_draft_prescriptions_strictly_excluded_from_patient_portal(patient_portal_fixture):
    """Draft prescriptions are strictly hidden from patient prescription list."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/prescriptions/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")

    # Draft medication must not appear
    assert "RX-TEST-DRAFT-003" not in content
    assert "Aspirin" not in content


def test_cancelled_prescriptions_displayed_separately(patient_portal_fixture):
    """Cancelled prescriptions are categorized separately with cancellation reasons."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/prescriptions/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")

    assert "Cancelled / Discontinued Prescriptions" in content
    assert "RX-TEST-CANCEL-002" in content
    assert "Replaced by alternative triptan" in content
    assert "Zolmitriptan" in content


# -----------------------------------------------------------------------------
# 4. Role-Based Access Control (RBAC) Tests
# -----------------------------------------------------------------------------

def test_unauthenticated_user_redirected_to_login():
    """Unauthenticated access to patient portal routes redirects to login."""
    client = DjangoTestClient()

    for path in ["/patient/history/", "/patient/prescriptions/", "/patient/consultation/1/"]:
        res = client.get(path)
        assert res.status_code == 302
        assert "/login/" in res["Location"]


def test_doctor_cannot_access_patient_history_route(patient_portal_fixture):
    """Physicians navigating to patient portal routes are redirected with Access Denied."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["doctor_user"])

    res = client.get("/patient/history/")
    assert res.status_code == 302
    assert res["Location"] == "/doctor/dashboard/"


def test_patient_dashboard_displays_clinical_metrics(patient_portal_fixture):
    """Patient dashboard displays updated medical records and prescription counts."""
    client = DjangoTestClient()
    client.force_login(patient_portal_fixture["patient1_user"])

    response = client.get("/patient/dashboard/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Completed Medical Records" in content
    assert "Active Prescriptions" in content
    assert "View Medical Records" in content

