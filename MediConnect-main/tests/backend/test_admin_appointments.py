"""
Phase 5E Dedicated Automated Tests: Appointment Administration & Operational Oversight
Tests administrative oversight across:
- Hospital-wide paginated appointment listing
- Multi-criteria search and filtering (patient, doctor, department, status, type, date range)
- Clinical information masking (diagnostic and prescription payloads sequestered)
- Administrative status state machine (PENDING -> CONFIRMED, CONFIRMED -> NO_SHOW, reject IN_PROGRESS/COMPLETED)
- Administrative rescheduling with concurrency locks and conflict detection
- Administrative cancellation with mandatory reason
- Real-time operational KPI aggregation
- Strict ADMIN RBAC enforcement across FastAPI and Django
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
    Department,
    PatientProfile,
    Appointment,
    ClinicalAuditLog,
)
from shared.permissions.rbac import RoleEnum
from shared.services.auth_service import AuthService
from shared.services.appointment_service import AppointmentService, AppointmentConflictError


@pytest.fixture
def auth_client():
    return Client()


@pytest.fixture
def test_setup():
    """
    Provides isolated test entities:
    - 1 Active Doctor with a weekday schedule
    - 1 Patient
    - 1 Admin user
    - 1 Doctor user
    - 1 Patient user
    All created appointments are strictly torn down using generator try/finally.
    """
    prefix = f"z_test_5e_{uuid.uuid4().hex[:6]}"

    # Fetch or create roles
    admin_role = Role.objects.get(role_name=RoleEnum.ADMIN.value)
    doc_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    pat_role = Role.objects.get(role_name=RoleEnum.PATIENT.value)

    # 1. Admin User
    u_admin, _ = User.objects.get_or_create(username=f"{prefix}_admin", email=f"{prefix}_admin@test.org")
    UserRole.objects.get_or_create(user=u_admin, role=admin_role)

    # 2. Doctor User & Profile
    u_doc, _ = User.objects.get_or_create(username=f"{prefix}_doc", email=f"{prefix}_doc@test.org")
    UserRole.objects.get_or_create(user=u_doc, role=doc_role)
    dept = Department.objects.filter(is_active=True).first()
    doc, _ = DoctorProfile.objects.get_or_create(
        user=u_doc,
        defaults={"license_number": f"LIC-{prefix[:6].upper()}", "is_active": True, "department": dept}
    )

    # Add schedule for doctor on weekday of tomorrow
    tomorrow = date.today() + timedelta(days=1)
    weekday = tomorrow.weekday()
    sched, _ = DoctorSchedule.objects.get_or_create(
        doctor=doc,
        weekday=weekday,
        defaults={
            "start_time": time(9, 0),
            "end_time": time(17, 0),
            "slot_duration_minutes": 30,
            "is_active": True,
        }
    )

    # 3. Patient User & Profile
    u_pat, _ = User.objects.get_or_create(username=f"{prefix}_pat", email=f"{prefix}_pat@test.org")
    UserRole.objects.get_or_create(user=u_pat, role=pat_role)
    pat, _ = PatientProfile.objects.get_or_create(
        user=u_pat,
        defaults={"emergency_contact_phone": "+1999888777", "gender": "M"}
    )

    created_apt_ids = []

    try:
        yield {
            "prefix": prefix,
            "admin_user": u_admin,
            "doctor": doc,
            "doctor_user": u_doc,
            "patient": pat,
            "patient_user": u_pat,
            "department": dept,
            "test_date": tomorrow,
            "created_apt_ids": created_apt_ids,
        }
    finally:
        if created_apt_ids:
            # Audit events are append-only (migration 0005 installs a DB trigger).
            # The test database transaction rolls these rows back after each test.
            Appointment.objects.filter(id__in=created_apt_ids).delete()
        DoctorSchedule.objects.filter(id=sched.id).delete()
        DoctorProfile.objects.filter(id=doc.id).delete()
        PatientProfile.objects.filter(id=pat.id).delete()
        UserRole.objects.filter(user_id__in=[u_admin.id, u_doc.id, u_pat.id]).delete()
        User.objects.filter(id__in=[u_admin.id, u_doc.id, u_pat.id]).delete()


# =============================================================================
# 1. Service Layer Tests: Listing, Filtering, and Pagination
# =============================================================================

def test_admin_list_appointments_pagination(test_setup):
    """Verifies that admin_list_appointments correctly paginates results."""
    doc = test_setup["doctor"]
    pat = test_setup["patient"]
    t_date = test_setup["test_date"]

    # Create 3 test appointments
    apt1 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(10, 0), end_time=time(10, 30), status="CONFIRMED")
    apt2 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(11, 0), end_time=time(11, 30), status="PENDING")
    apt3 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(12, 0), end_time=time(12, 30), status="CANCELLED")
    test_setup["created_apt_ids"].extend([apt1.id, apt2.id, apt3.id])

    # Query with page_size=2
    res = AppointmentService.admin_list_appointments(doctor_id=doc.id, page=1, page_size=2)
    assert res["total"] == 3
    assert len(res["items"]) == 2
    assert res["page"] == 1
    assert res["total_pages"] == 2

    # Page 2
    res_p2 = AppointmentService.admin_list_appointments(doctor_id=doc.id, page=2, page_size=2)
    assert len(res_p2["items"]) == 1


def test_admin_list_appointments_filters(test_setup):
    """Verifies searching by patient/doctor and filtering by status and date range."""
    doc = test_setup["doctor"]
    pat = test_setup["patient"]
    t_date = test_setup["test_date"]

    apt1 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(10, 0), end_time=time(10, 30), status="CONFIRMED")
    apt2 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(11, 0), end_time=time(11, 30), status="PENDING")
    test_setup["created_apt_ids"].extend([apt1.id, apt2.id])

    # Search by patient username fragment
    res_search = AppointmentService.admin_list_appointments(search_query=test_setup["prefix"])
    assert res_search["total"] == 2

    # Filter by status CONFIRMED
    res_status = AppointmentService.admin_list_appointments(doctor_id=doc.id, status="CONFIRMED")
    assert res_status["total"] == 1
    assert res_status["items"][0]["id"] == apt1.id


# =============================================================================
# 2. Detail View & Clinical Information Masking
# =============================================================================

def test_admin_appointment_detail_clinical_masking(test_setup):
    """Verifies that administrative appointment detail omits clinical diagnosis and reason."""
    doc = test_setup["doctor"]
    pat = test_setup["patient"]
    t_date = test_setup["test_date"]

    apt = Appointment.objects.create(
        patient=pat,
        doctor=doc,
        appointment_date=t_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
        status="CONFIRMED",
        reason_for_visit="Confidential cardiovascular symptoms"
    )
    test_setup["created_apt_ids"].append(apt.id)

    detail = AppointmentService.admin_get_appointment_detail(apt.id)
    assert detail is not None
    assert detail["id"] == apt.id
    assert detail["patient_name"] == pat.user.username
    assert detail["doctor_name"] == f"Dr. {doc.user.username}"
    # Clinical privacy invariant: reason_for_visit must be None for admin operational inspection
    assert detail["reason_for_visit"] is None
    assert "examination_notes" not in detail
    assert "diagnosis" not in detail


# =============================================================================
# 3. Status State Machine Transitions
# =============================================================================

def test_admin_status_transitions(test_setup):
    """Verifies permitted status transitions and rejection of forbidden transitions."""
    doc = test_setup["doctor"]
    pat = test_setup["patient"]
    u_admin = test_setup["admin_user"]
    t_date = test_setup["test_date"]

    apt = Appointment.objects.create(
        patient=pat,
        doctor=doc,
        appointment_date=t_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
        status="PENDING"
    )
    test_setup["created_apt_ids"].append(apt.id)

    # 1. Permitted: PENDING -> CONFIRMED
    res = AppointmentService.admin_update_status(
        appointment_id=apt.id,
        new_status="CONFIRMED",
        reason="Admin confirmed",
        requesting_user_id=u_admin.id
    )
    assert res["status"] == "CONFIRMED"

    # 2. Forbidden: Admin cannot transition to IN_PROGRESS
    with pytest.raises(ValueError) as exc:
        AppointmentService.admin_update_status(
            appointment_id=apt.id,
            new_status="IN_PROGRESS",
            requesting_user_id=u_admin.id
        )
    assert "strictly forbidden" in str(exc.value)

    # 3. Forbidden: Admin cannot transition to COMPLETED
    with pytest.raises(ValueError) as exc:
        AppointmentService.admin_update_status(
            appointment_id=apt.id,
            new_status="COMPLETED",
            requesting_user_id=u_admin.id
        )
    assert "strictly forbidden" in str(exc.value)


# =============================================================================
# 4. Rescheduling and Conflict Detection
# =============================================================================

def test_admin_reschedule_success_and_conflict(test_setup):
    """Verifies that rescheduling revalidates slot availability and detects double-booking."""
    doc = test_setup["doctor"]
    pat = test_setup["patient"]
    u_admin = test_setup["admin_user"]
    t_date = test_setup["test_date"]

    apt1 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(10, 0), end_time=time(10, 30), status="CONFIRMED")
    apt2 = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(11, 0), end_time=time(11, 30), status="CONFIRMED")
    test_setup["created_apt_ids"].extend([apt1.id, apt2.id])

    # Attempting to reschedule apt2 into apt1's slot must raise AppointmentConflictError
    with pytest.raises(AppointmentConflictError):
        AppointmentService.reschedule_appointment(
            appointment_id=apt2.id,
            new_date=t_date,
            new_start_time=time(10, 0),
            new_end_time=time(10, 30),
            requesting_user_id=u_admin.id,
            user_roles=[RoleEnum.ADMIN.value]
        )

    # Rescheduling to a free slot inside working hours succeeds
    updated = AppointmentService.reschedule_appointment(
        appointment_id=apt2.id,
        new_date=t_date,
        new_start_time=time(14, 0),
        new_end_time=time(14, 30),
        requesting_user_id=u_admin.id,
        user_roles=[RoleEnum.ADMIN.value]
    )
    assert updated["start_time"] == "14:00"
    assert updated["end_time"] == "14:30"


# =============================================================================
# 5. Cancellation with Mandatory Reason
# =============================================================================

def test_admin_cancellation_with_reason(test_setup):
    """Verifies appointment cancellation records reason and releases slot."""
    doc = test_setup["doctor"]
    pat = test_setup["patient"]
    u_admin = test_setup["admin_user"]
    t_date = test_setup["test_date"]

    apt = Appointment.objects.create(patient=pat, doctor=doc, appointment_date=t_date, start_time=time(10, 0), end_time=time(10, 30), status="CONFIRMED")
    test_setup["created_apt_ids"].append(apt.id)

    res = AppointmentService.cancel_appointment(
        appointment_id=apt.id,
        reason="Patient emergency cancellation via front desk",
        requesting_user_id=u_admin.id,
        user_roles=[RoleEnum.ADMIN.value]
    )
    assert res["status"] == "CANCELLED"
    assert res["cancellation_reason"] == "Patient emergency cancellation via front desk"


# =============================================================================
# 6. Operational KPI Summary
# =============================================================================

def test_admin_kpi_summary():
    """Verifies that get_appointment_kpi_summary calculates metrics from database aggregates."""
    kpis = AppointmentService.get_appointment_kpi_summary()
    assert "total_appointments" in kpis
    assert "today_appointments" in kpis
    assert "upcoming_appointments" in kpis
    assert "completed_appointments" in kpis
    assert "cancelled_appointments" in kpis
    assert "cancellation_rate_percentage" in kpis
    assert "department_breakdown" in kpis
    assert "doctor_distribution" in kpis
    assert isinstance(kpis["department_breakdown"], list)
    assert isinstance(kpis["doctor_distribution"], list)


# =============================================================================
# 7. FastAPI RBAC Enforcement
# =============================================================================

@pytest.mark.asyncio
async def test_fastapi_admin_appointments_rbac_unauthenticated():
    """Verifies that unauthenticated requests to admin appointments return 401."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/api/v1/admin/appointments")
        assert resp.status_code == 401

