"""
Phase 5C Dedicated Automated Tests: Hospital Doctor Account Management
Tests doctor account provisioning, medical license validation, department and speciality
affiliations, active/inactive status toggling, booking eligibility enforcement, and data retention.
"""

import os
import uuid
from datetime import date, time, timedelta
import pytest
from backend.fastapi_app.main import app
from django.test import Client
from apps.accounts.models import User, Role, UserRole
from apps.core.models import (
    DoctorProfile,
    DoctorSpeciality,
    Department,
    Speciality,
    PatientProfile,
    Appointment,
    DoctorSchedule,
)
from shared.permissions.rbac import RoleEnum
from shared.services.profile_service import ProfileService
from shared.services.appointment_service import AppointmentService
from shared.services.scheduling_service import SchedulingService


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


@pytest.fixture
def test_doctor_fixture():
    """Creates an isolated doctor, department, and specialities with strict teardown."""
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(
        name=f"Doc Dept {suffix}",
        code=f"DD_{suffix}",
        description="Department for doctor tests",
        is_active=True,
    )
    inactive_dept = Department.objects.create(
        name=f"Inactive Doc Dept {suffix}",
        code=f"IDD_{suffix}",
        description="Inactive Department for doctor tests",
        is_active=False,
    )
    spec1 = Speciality.objects.create(
        name=f"Doc Spec One {suffix}",
        code=f"DS1_{suffix}",
        department=dept,
        is_active=True,
    )
    spec2 = Speciality.objects.create(
        name=f"Doc Spec Two {suffix}",
        code=f"DS2_{suffix}",
        department=dept,
        is_active=True,
    )
    inactive_spec = Speciality.objects.create(
        name=f"Inactive Spec {suffix}",
        code=f"INS_{suffix}",
        department=dept,
        is_active=False,
    )

    doc_dict = ProfileService.admin_create_doctor(
        username=f"z_test_doc_{suffix.lower()}",
        email=f"z_test_doc_{suffix.lower()}@mediconnect.org",
        password="DoctorPassword123!",
        license_number=f"DOC-LIC-{suffix}",
        department_id=dept.id,
        speciality_ids=[spec1.id, spec2.id],
        primary_speciality_id=spec1.id,
        consultation_fee=125.00,
        qualifications="MBBS, MD",
        years_of_experience=8,
        bio="Test doctor profile bio",
        is_available_for_telehealth=True,
        is_active=True,
        phone="+1-555-0303",
    )
    doctor_profile = DoctorProfile.objects.get(id=doc_dict["id"])
    doctor_user = doctor_profile.user

    fixture_data = {
        "dept": dept,
        "inactive_dept": inactive_dept,
        "spec1": spec1,
        "spec2": spec2,
        "inactive_spec": inactive_spec,
        "doctor": doctor_profile,
        "user": doctor_user,
        "doc_dict": doc_dict,
        "suffix": suffix,
    }

    try:
        yield fixture_data
    finally:
        DoctorSchedule.objects.filter(doctor=doctor_profile).delete()
        DoctorSpeciality.objects.filter(doctor=doctor_profile).delete()
        DoctorProfile.objects.filter(id=doctor_profile.id).delete()
        UserRole.objects.filter(user=doctor_user).delete()
        User.objects.filter(id=doctor_user.id).delete()
        Speciality.objects.filter(id__in=[spec1.id, spec2.id, inactive_spec.id]).delete()
        Department.objects.filter(id__in=[dept.id, inactive_dept.id]).delete()


# =============================================================================
# 1. RBAC & Security Access Control
# =============================================================================

def test_unauthenticated_user_redirected_from_admin_doctors(auth_client):
    """Anonymous requests to /admin/doctors/ must redirect to login."""
    res = auth_client.get("/admin/doctors/")
    assert res.status_code == 302
    assert "/login/?next=/admin/doctors/" in res["Location"]


def test_patient_cannot_access_admin_doctors(auth_client, test_users):
    """Patients cannot access administrative doctor management."""
    auth_client.force_login(test_users["patient"])
    res = auth_client.get("/admin/doctors/")
    assert res.status_code == 302
    assert res["Location"] == "/patient/dashboard/"


def test_doctor_cannot_access_admin_doctors(auth_client, test_users):
    """Doctors cannot access administrative doctor management."""
    auth_client.force_login(test_users["doctor"])
    res = auth_client.get("/admin/doctors/")
    assert res.status_code == 302
    assert res["Location"] == "/doctor/dashboard/"


def test_admin_can_access_admin_doctors_page(auth_client, test_users):
    """Hospital Administrator accesses /admin/doctors/ with HTTP 200."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/admin/doctors/")
    assert res.status_code == 200
    content = res.content.decode("utf-8")
    assert "Doctor Account &" in content
    assert "Total Doctors" in content


# =============================================================================
# 2. Doctor Creation & Taxonomy Validation
# =============================================================================

def test_admin_create_doctor_success(auth_client, test_users, test_doctor_fixture):
    """Admin creates doctor account with active department and specialities."""
    auth_client.force_login(test_users["admin"])
    dept = test_doctor_fixture["dept"]
    spec1 = test_doctor_fixture["spec1"]
    suffix = uuid.uuid4().hex[:6].upper()

    username = f"z_test_doc_new_{suffix.lower()}"
    email = f"z_test_doc_new_{suffix.lower()}@mediconnect.org"
    license_num = f"MD-LIC-{suffix}"

    try:
        res = auth_client.post("/admin/doctors/", {
            "action": "create_doctor",
            "username": username,
            "email": email,
            "password": "DoctorPass123!",
            "phone": "+1-555-4444",
            "license_number": license_num,
            "department_id": str(dept.id),
            "speciality_ids": [str(spec1.id)],
            "primary_speciality_id": str(spec1.id),
            "consultation_fee": "175.00",
            "qualifications": "MBBS, MS",
            "years_of_experience": "10",
            "bio": "Experienced surgeon",
            "is_available_for_telehealth": "true",
            "is_active": "true",
        })
        assert res.status_code == 302

        doc_profile = DoctorProfile.objects.filter(license_number=license_num).first()
        assert doc_profile is not None
        assert doc_profile.user.username == username
        assert doc_profile.department_id == dept.id
        assert doc_profile.consultation_fee == 175.00
        assert doc_profile.specialities.filter(id=spec1.id).exists()
    finally:
        dp = DoctorProfile.objects.filter(license_number=license_num).first()
        if dp:
            DoctorSpeciality.objects.filter(doctor=dp).delete()
            u = dp.user
            dp.delete()
            if u:
                UserRole.objects.filter(user=u).delete()
                u.delete()


def test_create_doctor_duplicate_license_rejected(test_doctor_fixture):
    """Attempting to create a doctor with an existing license number raises ValueError."""
    existing_license = test_doctor_fixture["doctor"].license_number
    dept = test_doctor_fixture["dept"]

    with pytest.raises(ValueError, match="already registered"):
        ProfileService.admin_create_doctor(
            username="z_test_dup_lic",
            email="z_test_dup_lic@mediconnect.org",
            password="Password123!",
            license_number=existing_license,
            department_id=dept.id,
        )


def test_create_doctor_inactive_department_rejected(test_doctor_fixture):
    """Assigning doctor to an inactive department is rejected."""
    inactive_dept = test_doctor_fixture["inactive_dept"]

    with pytest.raises(ValueError, match="inactive department"):
        ProfileService.admin_create_doctor(
            username="z_test_inact_dept",
            email="z_test_inact_dept@mediconnect.org",
            password="Password123!",
            license_number="LIC-INACT-DEPT",
            department_id=inactive_dept.id,
        )


def test_create_doctor_inactive_speciality_rejected(test_doctor_fixture):
    """Assigning doctor to an inactive speciality is rejected."""
    dept = test_doctor_fixture["dept"]
    inactive_spec = test_doctor_fixture["inactive_spec"]

    with pytest.raises(ValueError, match="Cannot assign inactive speciality"):
        ProfileService.admin_create_doctor(
            username="z_test_inact_spec",
            email="z_test_inact_spec@mediconnect.org",
            password="Password123!",
            license_number="LIC-INACT-SPEC",
            department_id=dept.id,
            speciality_ids=[inactive_spec.id],
        )


# =============================================================================
# 3. Doctor Profile Editing
# =============================================================================

def test_admin_edit_doctor_profile(auth_client, test_users, test_doctor_fixture):
    """Admin updates doctor fee, qualifications, and telehealth modality."""
    auth_client.force_login(test_users["admin"])
    doc = test_doctor_fixture["doctor"]
    dept = test_doctor_fixture["dept"]
    spec1 = test_doctor_fixture["spec1"]

    res = auth_client.post("/admin/doctors/", {
        "action": "edit_doctor",
        "doctor_id": doc.id,
        "email": doc.user.email,
        "phone": "+1-555-8888",
        "license_number": doc.license_number,
        "department_id": str(dept.id),
        "speciality_ids": [str(spec1.id)],
        "primary_speciality_id": str(spec1.id),
        "consultation_fee": "250.00",
        "qualifications": "MBBS, MD, PhD",
        "years_of_experience": "12",
        "bio": "Senior clinician and researcher",
        "is_available_for_telehealth": "true",
        "is_active": "true",
    })
    assert res.status_code == 302

    doc.refresh_from_db()
    assert doc.consultation_fee == 250.00
    assert doc.qualifications == "MBBS, MD, PhD"
    assert doc.years_of_experience == 12
    assert doc.user.phone == "+1-555-8888"


# =============================================================================
# 4. Status Toggling & Booking Eligibility Enforcement
# =============================================================================

def test_admin_toggle_doctor_status(auth_client, test_users, test_doctor_fixture):
    """Admin deactivates and reactivates a doctor; User and DoctorProfile stay synchronized."""
    auth_client.force_login(test_users["admin"])
    doc = test_doctor_fixture["doctor"]
    doc_user = test_doctor_fixture["user"]

    # Deactivate
    res_deact = auth_client.post("/admin/doctors/", {
        "action": "toggle_doctor_status",
        "doctor_id": doc.id,
        "target_status": "false",
    })
    assert res_deact.status_code == 302

    doc.refresh_from_db()
    doc_user.refresh_from_db()
    assert doc.is_active is False
    assert doc_user.is_active is False

    # Reactivate
    res_act = auth_client.post("/admin/doctors/", {
        "action": "toggle_doctor_status",
        "doctor_id": doc.id,
        "target_status": "true",
    })
    assert res_act.status_code == 302

    doc.refresh_from_db()
    doc_user.refresh_from_db()
    assert doc.is_active is True
    assert doc_user.is_active is True


def test_inactive_doctor_cannot_be_booked(test_doctor_fixture, test_users):
    """An inactive doctor is rejected from appointment booking with clear error."""
    doc = test_doctor_fixture["doctor"]
    patient = test_users["patient"]
    pat_profile = patient.patient_profile

    # Deactivate doctor
    ProfileService.toggle_doctor_status(doc.id, is_active=False)
    doc.refresh_from_db()
    assert doc.is_active is False

    # Attempt booking
    with pytest.raises(ValueError, match="inactive|not found"):
        AppointmentService.book_appointment(
            patient_id=pat_profile.id,
            doctor_id=doc.id,
            appointment_date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(10, 30),
            appointment_type="IN_PERSON",
        )


def test_inactive_doctor_generates_zero_slots(test_doctor_fixture):
    """An inactive doctor returns zero availability slots."""
    doc = test_doctor_fixture["doctor"]

    # Add schedule shift for weekday 0 (Monday)
    DoctorSchedule.objects.create(
        doctor=doc,
        weekday=0,
        start_time=time(9, 0),
        end_time=time(12, 0),
        slot_duration_minutes=30,
        is_active=True,
    )

    # Deactivate doctor
    ProfileService.toggle_doctor_status(doc.id, is_active=False)
    doc.refresh_from_db()
    assert doc.is_active is False

    # Monday 2026-11-23
    slots = SchedulingService.generate_available_slots(doc.id, date(2026, 11, 23))
    assert len(slots) == 0, "Inactive doctor must produce 0 availability slots"


# =============================================================================
# 5. Non-Destructive Data Retention
# =============================================================================

def test_doctor_deactivation_preserves_historical_records(test_doctor_fixture, test_users):
    """Deactivating a doctor never deletes existing historical appointments or clinical data."""
    doc = test_doctor_fixture["doctor"]
    patient = test_users["patient"]
    pat_profile = patient.patient_profile

    apt = Appointment.objects.create(
        patient=pat_profile,
        doctor=doc,
        appointment_date=date(2026, 11, 1),
        start_time=time(14, 0),
        end_time=time(14, 30),
        status="COMPLETED",
        appointment_type="IN_PERSON",
    )

    try:
        ProfileService.toggle_doctor_status(doc.id, is_active=False)
        doc.refresh_from_db()
        assert doc.is_active is False

        # Past appointment must still exist
        assert Appointment.objects.filter(id=apt.id).exists()
        reloaded = Appointment.objects.get(id=apt.id)
        assert reloaded.doctor_id == doc.id
        assert reloaded.status == "COMPLETED"
    finally:
        apt.delete()
