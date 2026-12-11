"""
Phase 5D Dedicated Automated Tests: Schedule & Holiday Administration
Tests administrative control over:
- Doctor weekly working schedules and shifts
- Working hour and effective date range validation
- Scheduled doctor breaks and boundary checks
- Single-doctor and atomic hospital-wide holiday management
- Doctor unavailable periods
- Administrative dashboard KPIs
- Strict RBAC enforcement across Django and FastAPI
- Slot generation suppression and double-booking conflict prevention
- Non-destructive retention of historical appointment records
"""

import os
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
import uuid
from datetime import date, time, datetime, timedelta
import pytest
from httpx import AsyncClient, ASGITransport
from django.test import Client
from django.utils import timezone
from backend.fastapi_app.main import app
from apps.accounts.models import User, Role, UserRole
from apps.core.models import (
    DoctorProfile,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Department,
    Speciality,
    PatientProfile,
    Appointment,
)
from shared.permissions.rbac import RoleEnum
from shared.services.auth_service import AuthService
from shared.services.scheduling_service import SchedulingService
from shared.services.appointment_service import AppointmentService, AppointmentConflictError


@pytest.fixture
def auth_client():
    return Client()


@pytest.fixture
def test_users():
    """Provides existing system users for role authentication."""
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
def auth_tokens():
    """Generates bearer tokens for admin, doctor, and patient roles."""
    tokens = {}
    for role_name, username in [("admin", "admin"), ("doctor", "dr_smith"), ("patient", "patient_john")]:
        u = User.objects.filter(username=username).first()
        if u:
            tokens[role_name] = AuthService.generate_token(
                user_id=u.id,
                username=u.username,
                roles=[r.role_name for r in u.roles.all()]
            )
    return tokens


@pytest.fixture
def schedule_test_fixture():
    """
    Creates an isolated department, doctor, and patient with strict teardown.
    All records follow the z_test_ discipline.
    """
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(
        name=f"Sched Dept {suffix}",
        code=f"SD_{suffix}",
        is_active=True,
    )
    doc_user = User.objects.create_user(
        username=f"z_test_doc_sched_{suffix.lower()}",
        email=f"z_test_doc_sched_{suffix.lower()}@mediconnect.org",
        password="DoctorPassword123!",
        is_active=True,
    )
    doc_role, _ = Role.objects.get_or_create(role_name=RoleEnum.DOCTOR.value)
    UserRole.objects.create(user=doc_user, role=doc_role)
    doctor = DoctorProfile.objects.create(
        user=doc_user,
        license_number=f"LIC-SCHED-{suffix}",
        department=dept,
        consultation_fee=150.00,
        is_active=True,
        is_available_for_telehealth=True,
    )

    pat_user = User.objects.create_user(
        username=f"z_test_pat_sched_{suffix.lower()}",
        email=f"z_test_pat_sched_{suffix.lower()}@mediconnect.org",
        password="PatientPassword123!",
        is_active=True,
    )
    pat_role, _ = Role.objects.get_or_create(role_name=RoleEnum.PATIENT.value)
    UserRole.objects.create(user=pat_user, role=pat_role)
    patient = PatientProfile.objects.create(
        user=pat_user,
        date_of_birth=date(1990, 1, 1),
        gender="M",
    )

    yield {
        "doctor": doctor,
        "patient": patient,
        "department": dept,
        "suffix": suffix,
    }

    # Strict primary-key scoped teardown
    Appointment.objects.filter(doctor_id=doctor.id).delete()
    DoctorUnavailablePeriod.objects.filter(doctor_id=doctor.id).delete()
    DoctorHoliday.objects.filter(doctor_id=doctor.id).delete()
    DoctorBreak.objects.filter(doctor_id=doctor.id).delete()
    DoctorSchedule.objects.filter(doctor_id=doctor.id).delete()
    DoctorProfile.objects.filter(id=doctor.id).delete()
    UserRole.objects.filter(user_id=doc_user.id).delete()
    User.objects.filter(id=doc_user.id).delete()

    PatientProfile.objects.filter(id=patient.id).delete()
    UserRole.objects.filter(user_id=pat_user.id).delete()
    User.objects.filter(id=pat_user.id).delete()

    Department.objects.filter(id=dept.id).delete()


# =============================================================================
# 1. RBAC Access Control Tests (Django Web Interface)
# =============================================================================

def test_unauthenticated_user_redirected_from_admin_schedules(auth_client):
    """Anonymous requests to /admin/schedules/ must redirect to login."""
    res = auth_client.get("/admin/schedules/")
    assert res.status_code == 302
    assert "/login/?next=/admin/schedules/" in res["Location"]


def test_patient_cannot_access_admin_schedules(auth_client, test_users):
    """Patients cannot access schedule administration."""
    auth_client.force_login(test_users["patient"])
    res = auth_client.get("/admin/schedules/")
    assert res.status_code == 302
    assert res["Location"] == "/patient/dashboard/"


def test_doctor_cannot_access_admin_schedules(auth_client, test_users):
    """Doctors cannot access central hospital schedule administration."""
    auth_client.force_login(test_users["doctor"])
    res = auth_client.get("/admin/schedules/")
    assert res.status_code == 302
    assert res["Location"] == "/doctor/dashboard/"


def test_receptionist_cannot_access_admin_schedules(auth_client, test_users):
    """Receptionists cannot access central schedule administration."""
    auth_client.force_login(test_users["receptionist"])
    res = auth_client.get("/admin/schedules/")
    assert res.status_code == 302
    assert res["Location"] == "/receptionist/dashboard/"


def test_admin_can_access_admin_schedules(auth_client, test_users):
    """Hospital Administrators can access /admin/schedules/ with status 200."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/admin/schedules/")
    assert res.status_code == 200
    assert b"Doctor Schedules" in res.content
    assert b"Weekly Working Shifts" in res.content


# =============================================================================
# 2. Schedule Administration Business Logic & Validation
# =============================================================================

def test_create_working_schedule(schedule_test_fixture):
    """Creates a weekly schedule shift for a doctor."""
    doc = schedule_test_fixture["doctor"]
    sched = SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=0,  # Monday
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration_minutes=30,
    )
    assert sched["id"] is not None
    assert sched["doctor_id"] == doc.id
    assert sched["weekday"] == 0
    assert sched["start_time"] == "09:00"
    assert sched["end_time"] == "17:00"
    assert sched["is_active"] is True


def test_schedule_invalid_time_rejected(schedule_test_fixture):
    """Start time equal to or after end time must raise ValueError."""
    doc = schedule_test_fixture["doctor"]
    with pytest.raises(ValueError, match="Start time must precede end time"):
        SchedulingService.create_or_update_schedule(
            doctor_id=doc.id,
            weekday=1,
            start_time=time(17, 0),
            end_time=time(9, 0),
        )


def test_schedule_overlap_same_weekday_rejected(schedule_test_fixture):
    """Schedules with overlapping hours on the same weekday are rejected."""
    doc = schedule_test_fixture["doctor"]
    SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=2,  # Wednesday
        start_time=time(8, 0),
        end_time=time(12, 0),
    )
    with pytest.raises(ValueError, match="overlap"):
        SchedulingService.create_or_update_schedule(
            doctor_id=doc.id,
            weekday=2,
            start_time=time(11, 0),
            end_time=time(15, 0),
        )


def test_schedule_effective_date_overlap_allowed_if_non_intersecting(schedule_test_fixture):
    """Schedules on same weekday are allowed if their effective date windows do not intersect."""
    doc = schedule_test_fixture["doctor"]
    s1 = SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=3,  # Thursday
        start_time=time(9, 0),
        end_time=time(13, 0),
        effective_from=date(2026, 1, 1),
        effective_until=date(2026, 6, 30),
    )
    s2 = SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=3,
        start_time=time(9, 0),
        end_time=time(13, 0),
        effective_from=date(2026, 7, 1),
        effective_until=date(2026, 12, 31),
    )
    assert s1["id"] != s2["id"]


def test_toggle_schedule_status(schedule_test_fixture):
    """Toggling schedule status modifies is_active."""
    doc = schedule_test_fixture["doctor"]
    s = SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=4,
        start_time=time(10, 0),
        end_time=time(16, 0),
    )
    toggled = SchedulingService.toggle_schedule_status(s["id"], False)
    assert toggled["is_active"] is False

    toggled_back = SchedulingService.toggle_schedule_status(s["id"], True)
    assert toggled_back["is_active"] is True


def test_delete_schedule(schedule_test_fixture):
    """Admin can delete a working schedule shift."""
    doc = schedule_test_fixture["doctor"]
    s = SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=5,
        start_time=time(10, 0),
        end_time=time(14, 0),
    )
    assert SchedulingService.delete_schedule(s["id"]) is True
    assert DoctorSchedule.objects.filter(id=s["id"]).exists() is False


# =============================================================================
# 3. Break Administration & Working Hours Validation
# =============================================================================

def test_create_break_within_working_hours(schedule_test_fixture):
    """Breaks falling within scheduled working hours are accepted."""
    doc = schedule_test_fixture["doctor"]
    SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=0,
        start_time=time(8, 0),
        end_time=time(17, 0),
    )
    b = SchedulingService.create_or_update_break(
        doctor_id=doc.id,
        weekday=0,
        start_time=time(12, 0),
        end_time=time(13, 0),
        description="Lunch Break",
    )
    assert b["id"] is not None
    assert b["description"] == "Lunch Break"


def test_break_outside_working_hours_rejected(schedule_test_fixture):
    """Breaks outside the doctor's scheduled working hours are rejected."""
    doc = schedule_test_fixture["doctor"]
    SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=1,
        start_time=time(9, 0),
        end_time=time(13, 0),
    )
    with pytest.raises(ValueError, match="working hours"):
        SchedulingService.create_or_update_break(
            doctor_id=doc.id,
            weekday=1,
            start_time=time(14, 0),
            end_time=time(15, 0),
            description="Afternoon Break",
        )


def test_overlapping_breaks_rejected(schedule_test_fixture):
    """Overlapping breaks on the same weekday for the same doctor are rejected."""
    doc = schedule_test_fixture["doctor"]
    SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=2,
        start_time=time(8, 0),
        end_time=time(18, 0),
    )
    SchedulingService.create_or_update_break(
        doctor_id=doc.id,
        weekday=2,
        start_time=time(12, 0),
        end_time=time(13, 0),
        description="First Break",
    )
    with pytest.raises(ValueError, match="overlap"):
        SchedulingService.create_or_update_break(
            doctor_id=doc.id,
            weekday=2,
            start_time=time(12, 30),
            end_time=time(13, 30),
            description="Conflicting Break",
        )


# =============================================================================
# 4. Holiday Administration & Booking Conflict Enforcement
# =============================================================================

def test_hospital_wide_holiday_creation_and_duplicate_prevention(schedule_test_fixture):
    """Hospital-wide holiday atomically registers records and prevents duplicate entries."""
    test_date = date(2027, 1, 1)
    try:
        res1 = SchedulingService.create_hospital_holiday(
            holiday_date=test_date,
            description="New Year Hospital Closure",
            doctor_id=None
        )
        assert res1["hospital_wide"] is True
        assert res1["created_count"] >= 1

        # Idempotent second call should not crash and should create 0 duplicates
        res2 = SchedulingService.create_hospital_holiday(
            holiday_date=test_date,
            description="New Year Hospital Closure",
            doctor_id=None
        )
        assert res2["created_count"] == 0
    finally:
        DoctorHoliday.objects.filter(holiday_date=test_date).delete()


def test_holiday_suppresses_slots_and_prevents_booking(schedule_test_fixture):
    """When a doctor is on holiday, available slots are 0 and booking attempts are rejected."""
    doc = schedule_test_fixture["doctor"]
    patient = schedule_test_fixture["patient"]

    # Target date: next upcoming Wednesday
    today = timezone.localdate()
    days_ahead = (2 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    target_date = today + timedelta(days=days_ahead)

    SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=target_date.weekday(),
        start_time=time(9, 0),
        end_time=time(12, 0),
    )

    # Slots exist before holiday
    slots_before = SchedulingService.generate_available_slots(doc.id, target_date)
    assert len(slots_before) > 0

    # Declare holiday
    h = SchedulingService.create_hospital_holiday(
        holiday_date=target_date,
        description="Doctor Conference Day",
        doctor_id=doc.id
    )

    # Slots suppressed
    slots_after = SchedulingService.generate_available_slots(doc.id, target_date)
    assert len(slots_after) == 0

    # Direct booking attempt must fail with AppointmentConflictError
    with pytest.raises(AppointmentConflictError, match="holiday"):
        AppointmentService.book_appointment(
            patient_id=patient.id,
            doctor_id=doc.id,
            appointment_date=target_date,
            start_time=time(9, 0),
            end_time=time(9, 30),
            appointment_type="IN_PERSON",
        )

    # Deleting holiday restores slot availability
    SchedulingService.delete_holiday_by_id(h["id"])
    slots_restored = SchedulingService.generate_available_slots(doc.id, target_date)
    assert len(slots_restored) > 0


# =============================================================================
# 5. Doctor Unavailable Periods
# =============================================================================

def test_unavailable_period_suppresses_overlapping_slots(schedule_test_fixture):
    """Unavailable periods suppress bookable slots and reject booking."""
    doc = schedule_test_fixture["doctor"]
    patient = schedule_test_fixture["patient"]

    today = timezone.localdate()
    days_ahead = (4 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    target_date = today + timedelta(days=days_ahead)

    SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=target_date.weekday(),
        start_time=time(8, 0),
        end_time=time(12, 0),
    )

    # Add unavailable period from 09:00 to 11:00
    st_dt = timezone.make_aware(datetime.combine(target_date, time(9, 0)))
    et_dt = timezone.make_aware(datetime.combine(target_date, time(11, 0)))
    unavail = SchedulingService.create_unavailable_period(
        doctor_id=doc.id,
        start_datetime=st_dt,
        end_datetime=et_dt,
        reason="Emergency Surgery",
    )

    slots = SchedulingService.generate_available_slots(doc.id, target_date)
    slot_times = [s["start_time"] for s in slots]

    # Slots during 09:00-11:00 must be absent
    assert "09:00" not in slot_times
    assert "09:30" not in slot_times
    assert "10:00" not in slot_times
    assert "10:30" not in slot_times

    # Early/late slots remain available
    assert "08:00" in slot_times
    assert "11:00" in slot_times

    # Direct booking inside unavailable interval raises AppointmentConflictError
    with pytest.raises(AppointmentConflictError, match="unavailable"):
        AppointmentService.book_appointment(
            patient_id=patient.id,
            doctor_id=doc.id,
            appointment_date=target_date,
            start_time=time(9, 30),
            end_time=time(10, 0),
        )


# =============================================================================
# 6. Concurrency & Non-destructive Historical Appointment Retention
# =============================================================================

def test_historical_appointments_preserved_when_schedules_modified(schedule_test_fixture):
    """Modifying or deactivating a working schedule never deletes existing appointments."""
    doc = schedule_test_fixture["doctor"]
    patient = schedule_test_fixture["patient"]

    today = timezone.localdate()
    days_ahead = (1 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    target_date = today + timedelta(days=days_ahead)

    s = SchedulingService.create_or_update_schedule(
        doctor_id=doc.id,
        weekday=target_date.weekday(),
        start_time=time(10, 0),
        end_time=time(14, 0),
    )

    # Book an appointment
    apt = AppointmentService.book_appointment(
        patient_id=patient.id,
        doctor_id=doc.id,
        appointment_date=target_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
    )
    apt_id = apt["id"]

    # Deactivate the schedule
    SchedulingService.toggle_schedule_status(s["id"], False)

    # Verify the appointment is preserved intact
    persisted = Appointment.objects.filter(id=apt_id).first()
    assert persisted is not None
    assert persisted.status == "CONFIRMED"


# =============================================================================
# 7. FastAPI Administrative REST Endpoints
# =============================================================================

@pytest.mark.asyncio
async def test_fastapi_admin_schedules_rbac_unauthenticated():
    """Unauthenticated requests to /api/v1/admin/schedules return 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/admin/schedules")
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_fastapi_admin_schedules_rbac_forbidden_for_patient(auth_tokens):
    """Patient token requests to /api/v1/admin/schedules return 403."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['patient']}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/admin/schedules", headers=headers)
        assert res.status_code == 403


@pytest.mark.asyncio
async def test_fastapi_admin_schedules_kpi(auth_tokens):
    """Admin can fetch capacity metrics at /api/v1/admin/schedules/kpi."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/admin/schedules/kpi", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert "total_weekly_shifts" in data
        assert "active_breaks" in data
        assert "upcoming_holidays" in data


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_fastapi_admin_schedules_crud(auth_tokens, schedule_test_fixture):
    """Full CRUD lifecycle for working schedules via FastAPI administrative endpoints."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doc = schedule_test_fixture["doctor"]

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create schedule
        create_payload = {
            "doctor_id": doc.id,
            "weekday": 0,
            "start_time": "08:30",
            "end_time": "16:30",
            "slot_duration_minutes": 30,
        }
        res_create = await client.post("/api/v1/admin/schedules", json=create_payload, headers=headers)
        assert res_create.status_code == 201
        sched_data = res_create.json()
        sched_id = sched_data["id"]

        # 2. Get schedules list filtered by doctor
        res_list = await client.get(f"/api/v1/admin/schedules?doctor_id={doc.id}", headers=headers)
        assert res_list.status_code == 200
        assert len(res_list.json()) >= 1

        # 3. Toggle status
        res_toggle = await client.patch(
            f"/api/v1/admin/schedules/{sched_id}/status",
            json={"is_active": False},
            headers=headers
        )
        assert res_toggle.status_code == 200
        assert res_toggle.json()["is_active"] is False

        # 4. Delete schedule
        res_del = await client.delete(f"/api/v1/admin/schedules/{sched_id}", headers=headers)
        assert res_del.status_code == 204


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_fastapi_admin_holidays_crud(auth_tokens, schedule_test_fixture):
    """CRUD lifecycle for hospital holidays via FastAPI."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doc = schedule_test_fixture["doctor"]
    test_hdate = (date.today() + timedelta(days=45)).isoformat()

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create single doctor holiday
        res_create = await client.post(
            "/api/v1/admin/schedules/holidays",
            json={
                "holiday_date": test_hdate,
                "description": "API Test Holiday",
                "doctor_id": doc.id,
            },
            headers=headers
        )
        assert res_create.status_code == 201
        h_data = res_create.json()
        h_id = h_data["id"]

        # List holidays
        res_list = await client.get(f"/api/v1/admin/schedules/holidays?doctor_id={doc.id}", headers=headers)
        assert res_list.status_code == 200
        assert len(res_list.json()) >= 1

        # Delete holiday
        res_del = await client.delete(f"/api/v1/admin/schedules/holidays/{h_id}", headers=headers)
        assert res_del.status_code == 204

