"""
Phase 5A Foundation Tests: Hospital Administration & Doctor Portal Foundation
Tests role-based navigation, dashboard access controls, portal isolation,
and strict exclusion of administrators from confidential clinical data.
"""

import pytest
from backend.fastapi_app.main import app
from django.test import Client
from apps.accounts.models import User, Role, UserRole
from apps.core.models import (
    Department,
    Speciality,
    DoctorProfile,
    PatientProfile,
    Appointment,
    Consultation,
    Prescription,
    PrescriptionDocument,
)
from shared.permissions.rbac import RoleEnum, get_role_redirect_url
from shared.services.appointment_service import AppointmentService


@pytest.fixture
def auth_client():
    return Client()


@pytest.fixture
def test_users():
    """Provides standard role users for testing."""
    admin_user = User.objects.filter(username="admin").first()
    doctor_user = User.objects.filter(username="dr_smith").first()
    patient_user = User.objects.filter(username="patient_john").first()
    receptionist_user = User.objects.filter(username="receptionist_mary").first()
    return {
        "admin": admin_user,
        "doctor": doctor_user,
        "patient": patient_user,
        "receptionist": receptionist_user,
    }


# =============================================================================
# 1. Unauthenticated & Negative Access Control Tests
# =============================================================================

def test_unauthenticated_user_redirected_to_login(auth_client):
    """Anonymous requests to admin and doctor portals must redirect to login with next parameter."""
    res_admin = auth_client.get("/admin/dashboard/")
    assert res_admin.status_code == 302
    assert "/login/?next=/admin/dashboard/" in res_admin["Location"]

    res_doc = auth_client.get("/doctor/dashboard/")
    assert res_doc.status_code == 302
    assert "/login/?next=/doctor/dashboard/" in res_doc["Location"]


def test_patient_cannot_access_admin_dashboard(auth_client, test_users):
    """A patient must not access the hospital administrator dashboard."""
    auth_client.force_login(test_users["patient"])
    res = auth_client.get("/admin/dashboard/")
    assert res.status_code == 302
    assert res["Location"] == "/patient/dashboard/"


def test_doctor_cannot_access_admin_dashboard(auth_client, test_users):
    """A doctor must not access the hospital administrator dashboard."""
    auth_client.force_login(test_users["doctor"])
    res = auth_client.get("/admin/dashboard/")
    assert res.status_code == 302
    assert res["Location"] == "/doctor/dashboard/"


def test_receptionist_cannot_access_admin_dashboard(auth_client, test_users):
    """A receptionist must not access the hospital administrator dashboard."""
    auth_client.force_login(test_users["receptionist"])
    res = auth_client.get("/admin/dashboard/")
    assert res.status_code == 302
    assert res["Location"] == "/receptionist/dashboard/"


def test_admin_cannot_access_doctor_dashboard(auth_client, test_users):
    """An administrator who is not a doctor cannot access the doctor portal dashboard."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/doctor/dashboard/")
    assert res.status_code == 302
    assert res["Location"] == "/admin/dashboard/"


def test_admin_cannot_access_patient_dashboard(auth_client, test_users):
    """An administrator who is not a patient cannot access the patient portal dashboard."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/patient/dashboard/")
    assert res.status_code == 302
    assert res["Location"] == "/admin/dashboard/"


# =============================================================================
# 2. Authorized Portal Rendering Tests
# =============================================================================

def test_admin_can_access_admin_dashboard(auth_client, test_users):
    """An administrator successfully accesses the admin portal with operational metrics."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/admin/dashboard/")
    assert res.status_code == 200
    content = res.content.decode("utf-8")
    assert "Hospital Administrator Portal" in content
    assert "Hospital Infrastructure &amp; User Accounts" in content or "Hospital Infrastructure & User Accounts" in content
    assert "Appointment Operations &amp; Capacity" in content or "Appointment Operations & Capacity" in content
    assert "Registered Patients" in content
    assert "Active Verified Doctors" in content
    assert "Clinical Departments" in content
    assert "Medical Specialities" in content
    assert "Total System Users" in content
    assert "System Administrator" in content


def test_doctor_can_access_doctor_dashboard(auth_client, test_users):
    """A verified doctor successfully accesses the doctor dashboard."""
    auth_client.force_login(test_users["doctor"])
    res = auth_client.get("/doctor/dashboard/")
    assert res.status_code == 200
    content = res.content.decode("utf-8")
    assert "Doctor Consultation Dashboard" in content
    assert "Physician" in content
    assert "My Working Schedule" in content
    assert "Doctor Directory" in content


# =============================================================================
# 3. Clinical Privacy Invariant Tests: Admin Denied Clinical Data
# =============================================================================

def test_admin_cannot_access_doctor_consultation_workspace(auth_client, test_users):
    """Administrators are strictly forbidden from viewing the doctor consultation workspace."""
    auth_client.force_login(test_users["admin"])
    # Any appointment ID
    apt = Appointment.objects.first()
    if apt:
        res = auth_client.get(f"/doctor/consultation/{apt.id}/")
        assert res.status_code == 403, "Administrator must receive HTTP 403 Forbidden on clinical workspace"


def test_admin_cannot_access_patient_history_portal(auth_client, test_users):
    """Administrators are strictly forbidden from viewing the patient medical records portal."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/patient/history/")
    assert res.status_code in (403, 302), "Administrator must not access patient history portal"


def test_admin_cannot_download_prescription_documents(auth_client, test_users):
    """
    Administrators cannot download patient digital prescription PDFs.
    Verified at both view level (redirect/denied) and service level (PermissionDenied).
    """
    from shared.services.prescription_document_service import PrescriptionDocumentService
    from django.core.exceptions import PermissionDenied

    admin = test_users["admin"]
    auth_client.force_login(admin)

    doc = PrescriptionDocument.objects.first()
    if doc:
        # View level check
        res = auth_client.get(f"/patient/prescriptions/{doc.prescription_id}/download/")
        assert res.status_code in (302, 403), "Administrator must be denied clinical PDF download at view level"

        # Service level check
        with pytest.raises(PermissionDenied):
            PrescriptionDocumentService.get_document_for_download(
                prescription_id=doc.prescription_id,
                requesting_user_id=admin.id,
                user_roles=admin.role_names
            )


def test_admin_appointment_oversight_redacts_clinical_reason(test_users):
    """
    Service-level privacy test:
    When an administrator calls AppointmentService.list_appointments,
    the confidential 'reason_for_visit' and consultation linkage are redacted to None.
    """
    admin = test_users["admin"]
    doctor = test_users["doctor"]

    admin_apts = AppointmentService.list_appointments(
        requesting_user_id=admin.id,
        user_roles=admin.role_names
    )
    for apt in admin_apts:
        assert apt["reason_for_visit"] is None, "Clinical reason_for_visit must be None for admin operational lists"
        assert apt["consultation_id"] is None, "Consultation pointer must be None for admin operational lists"

    # In contrast, when the doctor views their appointments, reason_for_visit is preserved
    doc_apts = AppointmentService.list_appointments(
        requesting_user_id=doctor.id,
        user_roles=doctor.role_names
    )
    if doc_apts:
        # At least one doctor appointment has a string or empty string reason, not forced to None
        assert any(a["reason_for_visit"] is not None for a in doc_apts)


# =============================================================================
# 4. Role Dispatcher Verification
# =============================================================================

def test_role_redirect_dispatch():
    """Verify that get_role_redirect_url dispatches each role to their respective portal."""
    assert get_role_redirect_url(["ADMIN"]) == "/admin/dashboard/"
    assert get_role_redirect_url(["DOCTOR"]) == "/doctor/dashboard/"
    assert get_role_redirect_url(["RECEPTIONIST"]) == "/receptionist/dashboard/"
    assert get_role_redirect_url(["PATIENT"]) == "/patient/dashboard/"
    assert get_role_redirect_url([]) == "/login/"
