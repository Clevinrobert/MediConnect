"""
Phase 5B Remediation Tests: Department Booking Eligibility Enforcement
Verifies that inactive departments and specialities cannot be used for new doctor bookings,
while preserving historical records, doctors without departments, and concurrency locking.
"""

import uuid
from datetime import date, time, timedelta
import pytest
from django.utils import timezone
from httpx import AsyncClient, ASGITransport
from backend.fastapi_app.main import app
from apps.accounts.models import User
from apps.core.models import (
    Department,
    Speciality,
    DoctorProfile,
    PatientProfile,
    DoctorSchedule,
    Appointment,
    DoctorSpeciality,
)
from shared.services.auth_service import AuthService
from shared.services.appointment_service import AppointmentService
from shared.services.profile_service import ProfileService
from shared.services.scheduling_service import SchedulingService


@pytest.fixture
def test_data():
    """Sets up isolated test doctors, departments, patient, and schedules for eligibility verification."""
    suffix = uuid.uuid4().hex[:6].upper()

    # Active and Inactive Departments
    active_dept = Department.objects.create(
        name=f"Active Cardiology {suffix}",
        code=f"AC_{suffix}",
        is_active=True
    )
    inactive_dept = Department.objects.create(
        name=f"Inactive Neurology {suffix}",
        code=f"IN_{suffix}",
        is_active=False
    )

    # Active and Inactive Specialities
    active_spec = Speciality.objects.create(
        name=f"Active Spec {suffix}",
        code=f"AS_{suffix}",
        department=active_dept,
        is_active=True
    )
    inactive_spec = Speciality.objects.create(
        name=f"Inactive Spec {suffix}",
        code=f"IS_{suffix}",
        department=active_dept,
        is_active=False
    )

    # Users (using z_test_ prefix to preserve ordering and valid TLD for EmailStr)
    user_active_doc = User.objects.create(
        username=f"z_test_doc_act_{suffix}",
        email=f"z_test_doc_act_{suffix}@mediconnect.org",
        is_active=True
    )
    user_inactive_dept_doc = User.objects.create(
        username=f"z_test_doc_inadept_{suffix}",
        email=f"z_test_doc_inadept_{suffix}@mediconnect.org",
        is_active=True
    )
    user_no_dept_doc = User.objects.create(
        username=f"z_test_doc_nodept_{suffix}",
        email=f"z_test_doc_nodept_{suffix}@mediconnect.org",
        is_active=True
    )
    user_inact_doc = User.objects.create(
        username=f"z_test_doc_inact_{suffix}",
        email=f"z_test_doc_inact_{suffix}@mediconnect.org",
        is_active=True
    )

    # Isolated Patient for this test fixture
    patient_user = User.objects.create(
        username=f"z_test_pat_elig_{suffix}",
        email=f"z_test_pat_elig_{suffix}@mediconnect.org",
        is_active=True
    )
    patient = PatientProfile.objects.create(user=patient_user)
    patient_token = AuthService.generate_token(
        user_id=patient_user.id,
        username=patient_user.username,
        roles=["PATIENT"]
    )

    # Doctor Profiles
    doc_active = DoctorProfile.objects.create(
        user=user_active_doc,
        department=active_dept,
        license_number=f"LIC-ACT-{suffix}",
        consultation_fee=150.00,
        is_active=True
    )
    doc_inact_dept = DoctorProfile.objects.create(
        user=user_inactive_dept_doc,
        department=inactive_dept,
        license_number=f"LIC-INACTDEPT-{suffix}",
        consultation_fee=120.00,
        is_active=True
    )
    doc_no_dept = DoctorProfile.objects.create(
        user=user_no_dept_doc,
        department=None,
        license_number=f"LIC-NODEPT-{suffix}",
        consultation_fee=100.00,
        is_active=True
    )
    doc_disabled = DoctorProfile.objects.create(
        user=user_inact_doc,
        department=active_dept,
        license_number=f"LIC-DISABLED-{suffix}",
        consultation_fee=110.00,
        is_active=False
    )

    # Link specialities
    DoctorSpeciality.objects.create(doctor=doc_active, speciality=active_spec, is_primary=True)
    DoctorSpeciality.objects.create(doctor=doc_active, speciality=inactive_spec, is_primary=False)

    # Schedules for tomorrow (weekday)
    tomorrow = (timezone.localdate() if hasattr(timezone, "localdate") else date.today()) + timedelta(days=1)
    weekday = tomorrow.weekday()

    for d in [doc_active, doc_inact_dept, doc_no_dept, doc_disabled]:
        DoctorSchedule.objects.create(
            doctor=d,
            weekday=weekday,
            start_time=time(9, 0),
            end_time=time(17, 0),
            slot_duration_minutes=30,
            is_active=True
        )

    fixture_data = {
        "active_dept": active_dept,
        "inactive_dept": inactive_dept,
        "active_spec": active_spec,
        "inactive_spec": inactive_spec,
        "doc_active": doc_active,
        "doc_inact_dept": doc_inact_dept,
        "doc_no_dept": doc_no_dept,
        "doc_disabled": doc_disabled,
        "patient": patient,
        "patient_token": patient_token,
        "booking_date": tomorrow,
    }

    try:
        yield fixture_data
    finally:
        # Isolated non-destructive cleanup of fixture-specific primary keys
        Appointment.objects.filter(doctor__in=[doc_active, doc_inact_dept, doc_no_dept, doc_disabled]).delete()
        Appointment.objects.filter(patient=patient).delete()
        DoctorSchedule.objects.filter(doctor__in=[doc_active, doc_inact_dept, doc_no_dept, doc_disabled]).delete()
        DoctorSpeciality.objects.filter(doctor__in=[doc_active, doc_inact_dept, doc_no_dept, doc_disabled]).delete()
        DoctorProfile.objects.filter(id__in=[doc_active.id, doc_inact_dept.id, doc_no_dept.id, doc_disabled.id]).delete()
        PatientProfile.objects.filter(id=patient.id).delete()
        Speciality.objects.filter(id__in=[active_spec.id, inactive_spec.id]).delete()
        Department.objects.filter(id__in=[active_dept.id, inactive_dept.id]).delete()
        User.objects.filter(id__in=[user_active_doc.id, user_inactive_dept_doc.id, user_no_dept_doc.id, user_inact_doc.id, patient_user.id]).delete()


# =============================================================================
# 1. Booking Service Eligibility Tests
# =============================================================================

def test_booking_allowed_for_active_doctor_and_active_dept(test_data):
    """Scenario 1: Active doctor in an active department allows appointment booking."""
    res = AppointmentService.book_appointment(
        patient_id=test_data["patient"].id,
        doctor_id=test_data["doc_active"].id,
        appointment_date=test_data["booking_date"],
        start_time=time(9, 0),
        end_time=time(9, 30),
        appointment_type="IN_PERSON",
        reason_for_visit="Routine Cardiology Follow-up"
    )
    assert res is not None
    assert res["doctor_id"] == test_data["doc_active"].id
    assert res["status"] == "CONFIRMED"


def test_booking_rejected_for_active_doctor_and_inactive_dept(test_data):
    """Scenario 2: Active doctor belonging to an inactive department must be rejected."""
    with pytest.raises(ValueError) as excinfo:
        AppointmentService.book_appointment(
            patient_id=test_data["patient"].id,
            doctor_id=test_data["doc_inact_dept"].id,
            appointment_date=test_data["booking_date"],
            start_time=time(9, 0),
            end_time=time(9, 30),
            appointment_type="IN_PERSON",
            reason_for_visit="Neurology Consult"
        )
    assert "assigned department" in str(excinfo.value)
    assert "is currently inactive" in str(excinfo.value)


def test_booking_allowed_for_active_doctor_without_dept(test_data):
    """Scenario 3: Active doctor without an assigned department retains existing booking capability."""
    res = AppointmentService.book_appointment(
        patient_id=test_data["patient"].id,
        doctor_id=test_data["doc_no_dept"].id,
        appointment_date=test_data["booking_date"],
        start_time=time(14, 0),
        end_time=time(14, 30),
        appointment_type="IN_PERSON",
        reason_for_visit="General Practice Checkup"
    )
    assert res is not None
    assert res["doctor_id"] == test_data["doc_no_dept"].id
    assert res["status"] == "CONFIRMED"


def test_booking_rejected_for_inactive_doctor(test_data):
    """Scenario 4: Disabled/inactive doctor must be rejected."""
    with pytest.raises(ValueError) as excinfo:
        AppointmentService.book_appointment(
            patient_id=test_data["patient"].id,
            doctor_id=test_data["doc_disabled"].id,
            appointment_date=test_data["booking_date"],
            start_time=time(9, 0),
            end_time=time(9, 30),
            appointment_type="IN_PERSON"
        )
    assert "is not found or inactive" in str(excinfo.value)


# =============================================================================
# 2. Doctor Search & Directory Filtering Tests
# =============================================================================

def test_doctor_search_excludes_doctors_in_inactive_departments(test_data):
    """Scenario 5: ProfileService.search_doctors() excludes doctors in inactive departments."""
    docs = ProfileService.search_doctors()
    doc_ids = [d["id"] for d in docs]
    assert test_data["doc_active"].id in doc_ids
    assert test_data["doc_inact_dept"].id not in doc_ids


def test_doctor_search_includes_doctors_in_active_departments(test_data):
    """Scenario 6: Active doctor in active department is visible in directory search."""
    docs = ProfileService.search_doctors(department_id=test_data["active_dept"].id)
    doc_ids = [d["id"] for d in docs]
    assert test_data["doc_active"].id in doc_ids


def test_doctor_search_preserves_doctors_without_department(test_data):
    """Scenario 7: Doctors with department=None remain visible in public search."""
    docs = ProfileService.search_doctors()
    doc_ids = [d["id"] for d in docs]
    assert test_data["doc_no_dept"].id in doc_ids


def test_doctor_search_speciality_filter_excludes_inactive_speciality(test_data):
    """Scenario 8: Filtering by inactive speciality ID yields zero matching doctors."""
    docs = ProfileService.search_doctors(speciality_id=test_data["inactive_spec"].id)
    assert len(docs) == 0


# =============================================================================
# 3. Available Slot Generation Tests
# =============================================================================

def test_slot_generation_empty_for_doctor_in_inactive_department(test_data):
    """Scenario 9: Available slots computation returns [] when doctor's department is inactive."""
    slots_active = SchedulingService.generate_available_slots(
        test_data["doc_active"].id,
        test_data["booking_date"]
    )
    assert len(slots_active) > 0

    slots_inactive = SchedulingService.generate_available_slots(
        test_data["doc_inact_dept"].id,
        test_data["booking_date"]
    )
    assert len(slots_inactive) == 0


# =============================================================================
# 4. Historical Records & Direct API Rejection Tests
# =============================================================================

def test_historical_appointments_remain_accessible_after_department_deactivation(test_data):
    """Scenario 10: Existing appointments remain readable after department deactivation."""
    # First book an appointment while active at a non-conflicting time
    apt_date = test_data["booking_date"]
    apt = AppointmentService.book_appointment(
        patient_id=test_data["patient"].id,
        doctor_id=test_data["doc_active"].id,
        appointment_date=apt_date,
        start_time=time(15, 0),
        end_time=time(15, 30),
        reason_for_visit="Historical Test Visit"
    )

    # Deactivate the department
    test_data["active_dept"].is_active = False
    test_data["active_dept"].save(update_fields=["is_active"])

    # List appointments for patient
    all_apts = AppointmentService.list_appointments(
        requesting_user_id=test_data["patient"].user.id,
        user_roles=["PATIENT"]
    )
    apt_ids = [a["id"] for a in all_apts]
    assert apt["id"] in apt_ids


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_direct_fastapi_booking_rejected_for_inactive_department(test_data):
    """Scenario 11: Direct POST /api/v1/appointments is rejected when doctor's department is inactive."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {test_data['patient_token']}"}
    payload = {
        "doctor_id": test_data["doc_inact_dept"].id,
        "appointment_date": test_data["booking_date"].isoformat(),
        "start_time": "11:00",
        "end_time": "11:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Direct API Attempt"
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post("/api/v1/appointments", json=payload, headers=headers)
        assert res.status_code == 400
        data = res.json()
        error_msg = data.get("message") or (data.get("error") and data["error"].get("message")) or data.get("detail", "")
        assert "assigned department" in error_msg
        assert "is currently inactive" in error_msg
