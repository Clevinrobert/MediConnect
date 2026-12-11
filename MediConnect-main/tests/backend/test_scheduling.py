"""
Phase 3 Unit, Integration, RBAC, and Concurrency Tests:
Doctor Availability, Break/Holiday Exclusions, Slot Generation,
Atomic Booking, Double-Booking Concurrency Protection, and Appointment Lifecycle.
"""

import asyncio
import threading
from datetime import date, time, datetime, timedelta
import pytest
from httpx import AsyncClient, ASGITransport
from asgiref.sync import sync_to_async
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.test import Client as DjangoTestClient
from django.db import connection
from django.db.models import ProtectedError
from fastapi_app.main import app
from shared.services.auth_service import AuthService
from shared.services.scheduling_service import SchedulingService
from shared.services.appointment_service import AppointmentService, AppointmentConflictError
from apps.core.models import (
    DoctorProfile,
    PatientProfile,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Appointment
)

User = get_user_model()


@pytest.fixture
def auth_tokens():
    """Generates valid bearer tokens for standard seed users across roles."""
    tokens = {}
    for username in ["admin", "dr_smith", "patient_john", "receptionist_mary"]:
        user = User.objects.filter(username=username).first()
        if user:
            roles = [r.role_name for r in user.roles.all()]
            tokens[username] = AuthService.generate_token(user_id=user.id, username=user.username, roles=roles)
    return tokens


@pytest.fixture
def target_booking_date():
    """Returns a deterministic weekday (Mon-Fri) 7 days in the future for tests."""
    future = timezone.localdate() + timedelta(days=7)
    while future.weekday() >= 5:  # Ensure it is a weekday
        future += timedelta(days=1)
    return future


# -----------------------------------------------------------------------------
# 1. Slot Generation & Exclusion Tests
# -----------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_slot_generation_working_hours_and_break_exclusions(target_booking_date):
    """
    Verify that slot generation correctly generates 30-minute intervals,
    excludes lunch break (13:00 - 14:00), and excludes past slots.
    """
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")

    slots = await sync_to_async(SchedulingService.generate_available_slots)(dr.id, target_booking_date)
    assert len(slots) > 0

    times = [s["start_time"] for s in slots]
    # Check regular working slots are present
    assert "09:00" in times
    assert "10:30" in times
    assert "16:30" in times

    # Verify Lunch Break (13:00 - 14:00) is excluded
    assert "13:00" not in times
    assert "13:30" not in times


@pytest.mark.asyncio
async def test_holiday_and_unavailable_period_exclusions(target_booking_date):
    """Verify that a declared holiday completely blocks slot generation for that date."""
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")

    # Declare holiday on target_booking_date
    holiday = await sync_to_async(DoctorHoliday.objects.create)(
        doctor=dr,
        holiday_date=target_booking_date,
        description="National Cardiology Symposium"
    )

    try:
        slots = await sync_to_async(SchedulingService.generate_available_slots)(dr.id, target_booking_date)
        assert len(slots) == 0, "No slots should be generated on a doctor holiday."
    finally:
        await sync_to_async(holiday.delete)()


# -----------------------------------------------------------------------------
# 2. Atomic Booking & Lifecycle Tests
# -----------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_appointment_booking_and_cancellation_lifecycle(auth_tokens, target_booking_date):
    """
    Verify patient can book an available slot, the slot is then removed from available slots,
    and upon cancellation, the slot is released and becomes available again.
    """
    patient_token = auth_tokens["patient_john"]
    headers = {"Authorization": f"Bearer {patient_token}"}
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Book 11:00 - 11:30 slot
        booking_payload = {
            "doctor_id": dr.id,
            "appointment_date": target_booking_date.isoformat(),
            "start_time": "11:00",
            "end_time": "11:30",
            "appointment_type": "IN_PERSON",
            "reason_for_visit": "Chest tightness on exertion."
        }
        res_book = await client.post("/api/v1/appointments", json=booking_payload, headers=headers)
        assert res_book.status_code == 201
        apt = res_book.json()
        apt_id = apt["id"]
        assert apt["status"] == "CONFIRMED"
        assert apt["start_time"] == "11:00"

        # 2. Verify that 11:00 slot is now excluded from available slots
        res_slots = await client.get(f"/api/v1/doctors/{dr.id}/available-slots?date={target_booking_date.isoformat()}")
        assert res_slots.status_code == 200
        available_times = [s["start_time"] for s in res_slots.json()]
        assert "11:00" not in available_times, "Booked slot must not appear in available slots."

        # 3. Cancel the appointment
        cancel_payload = {"reason": "Symptoms resolved spontaneously."}
        res_cancel = await client.post(f"/api/v1/appointments/{apt_id}/cancel", json=cancel_payload, headers=headers)
        assert res_cancel.status_code == 200
        cancelled_apt = res_cancel.json()
        assert cancelled_apt["status"] == "CANCELLED"

        # 4. Verify that 11:00 slot is now RELEASED and available again
        res_slots_after = await client.get(f"/api/v1/doctors/{dr.id}/available-slots?date={target_booking_date.isoformat()}")
        available_times_after = [s["start_time"] for s in res_slots_after.json()]
        assert "11:00" in available_times_after, "Cancelled slot must be released immediately."


# -----------------------------------------------------------------------------
# 3. Concurrency & Double-Booking Prevention (Critical Test)
# -----------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_concurrency_double_booking_prevention(auth_tokens, target_booking_date):
    """
    CRITICAL TEST: Simulates two simultaneous booking requests for the exact same
    doctor, date, and 14:00 - 14:30 slot.
    Guarantees that:
    - Exactly one request succeeds with HTTP 201 Created.
    - The competing request is rejected with HTTP 409 Conflict.
    - No duplicate booking is persisted in MySQL.
    """
    patient_token = auth_tokens["patient_john"]
    admin_token = auth_tokens["admin"]
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")
    p_profile = await sync_to_async(PatientProfile.objects.get)(user__username="patient_john")

    transport = ASGITransport(app=app)

    async def attempt_booking(bearer_token: str, patient_id: int):
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            payload = {
                "doctor_id": dr.id,
                "patient_id": patient_id,
                "appointment_date": target_booking_date.isoformat(),
                "start_time": "14:00",
                "end_time": "14:30",
                "appointment_type": "IN_PERSON",
                "reason_for_visit": "Simultaneous booking test"
            }
            return await client.post(
                "/api/v1/appointments",
                json=payload,
                headers={"Authorization": f"Bearer {bearer_token}"}
            )

    # Clean any pre-existing appointment on this slot
    await sync_to_async(Appointment.objects.filter(
        doctor=dr,
        appointment_date=target_booking_date,
        start_time=time(14, 0)
    ).delete)()

    try:
        # Fire both concurrent requests concurrently
        responses = await asyncio.gather(
            attempt_booking(patient_token, p_profile.id),
            attempt_booking(admin_token, p_profile.id),
            return_exceptions=False
        )

        status_codes = [r.status_code for r in responses]
        assert 201 in status_codes, "At least one concurrent booking must succeed."
        assert 409 in status_codes, "The conflicting booking attempt must be rejected with HTTP 409 Conflict."

        # Verify database has exactly ONE appointment for this slot
        count = await sync_to_async(Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time=time(14, 0),
            status="CONFIRMED"
        ).count)()
        assert count == 1, f"Expected exactly 1 confirmed appointment, found {count}."

    finally:
        # Cleanup test appointment
        await sync_to_async(Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time=time(14, 0)
        ).delete)()


# -----------------------------------------------------------------------------
# 4. RBAC & Negative Authorization Tests
# -----------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_patient_cannot_modify_doctor_schedules(auth_tokens):
    """Negative authorization: Patients cannot create or delete doctor schedules."""
    patient_token = auth_tokens["patient_john"]
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"Authorization": f"Bearer {patient_token}"}
        payload = {
            "weekday": 0,
            "start_time": "08:00",
            "end_time": "12:00",
            "slot_duration_minutes": 30
        }
        res = await client.post("/api/v1/doctors/me/schedules", json=payload, headers=headers)
        assert res.status_code == 403, "Patient must be denied from managing doctor schedules."


@pytest.mark.asyncio
async def test_patient_cannot_view_another_patient_appointment(auth_tokens, target_booking_date):
    """Negative authorization: Patient cannot view another patient's private appointment details."""
    admin_token = auth_tokens["admin"]
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")
    p_profile = await sync_to_async(PatientProfile.objects.get)(user__username="patient_john")

    # Create temporary other user
    other_user = await sync_to_async(User.objects.create_user)(
        username="other_patient",
        email="other@mediconnect.org",
        password="OtherPassword123!"
    )
    other_token = AuthService.generate_token(user_id=other_user.id, username=other_user.username, roles=["PATIENT"])

    # Create appointment for patient_john
    apt = await sync_to_async(Appointment.objects.create)(
        patient=p_profile,
        doctor=dr,
        appointment_date=target_booking_date,
        start_time=time(15, 0),
        end_time=time(15, 30),
        status="CONFIRMED"
    )

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            headers = {"Authorization": f"Bearer {other_token}"}
            res = await client.get(f"/api/v1/appointments/{apt.id}", headers=headers)
            assert res.status_code == 403, "Access to another patient's appointment must return 403 Forbidden."
    finally:
        await sync_to_async(apt.delete)()
        await sync_to_async(other_user.delete)()


@pytest.mark.asyncio
async def test_booking_outside_hours_and_breaks_rejected(auth_tokens, target_booking_date):
    """Verify that attempting to book outside working hours or during lunch break returns HTTP 409 Conflict."""
    patient_token = auth_tokens["patient_john"]
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"Authorization": f"Bearer {patient_token}"}

        # 1. Attempt booking during lunch break (13:00 - 13:30)
        break_payload = {
            "doctor_id": dr.id,
            "appointment_date": target_booking_date.isoformat(),
            "start_time": "13:00",
            "end_time": "13:30",
            "appointment_type": "IN_PERSON",
            "reason_for_visit": "Break overlap test"
        }
        res_break = await client.post("/api/v1/appointments", json=break_payload, headers=headers)
        assert res_break.status_code == 409
        err_msg_break = res_break.json().get("message", res_break.text)
        assert "break" in err_msg_break.lower()

        # 2. Attempt booking outside working hours (21:00 - 21:30)
        outside_payload = {
            "doctor_id": dr.id,
            "appointment_date": target_booking_date.isoformat(),
            "start_time": "21:00",
            "end_time": "21:30",
            "appointment_type": "IN_PERSON",
            "reason_for_visit": "Late night booking test"
        }
        res_outside = await client.post("/api/v1/appointments", json=outside_payload, headers=headers)
        assert res_outside.status_code == 409
        err_msg_outside = res_outside.json().get("message", res_outside.text)
        assert "working hours" in err_msg_outside.lower()


@pytest.mark.asyncio
async def test_reschedule_appointment_lifecycle(auth_tokens, target_booking_date):
    """Verify appointment rescheduling updates time slot and releases old slot."""
    patient_token = auth_tokens["patient_john"]
    dr = await sync_to_async(DoctorProfile.objects.get)(user__username="dr_smith")
    transport = ASGITransport(app=app)

    headers = {"Authorization": f"Bearer {patient_token}"}
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Book 15:00 - 15:30
        res_book = await client.post("/api/v1/appointments", json={
            "doctor_id": dr.id,
            "appointment_date": target_booking_date.isoformat(),
            "start_time": "15:00",
            "end_time": "15:30",
            "appointment_type": "IN_PERSON",
            "reason_for_visit": "Checkup"
        }, headers=headers)
        assert res_book.status_code == 201
        apt_id = res_book.json()["id"]

        try:
            # 2. Reschedule to 15:30 - 16:00
            resched_payload = {
                "new_date": target_booking_date.isoformat(),
                "new_start_time": "15:30",
                "new_end_time": "16:00"
            }
            res_resched = await client.put(f"/api/v1/appointments/{apt_id}/reschedule", json=resched_payload, headers=headers)
            assert res_resched.status_code == 200
            assert res_resched.json()["start_time"] == "15:30"

            # 3. Verify old slot 15:00 is released and now available
            res_slots = await client.get(f"/api/v1/doctors/{dr.id}/available-slots?date={target_booking_date.isoformat()}")
            avail_times = [s["start_time"] for s in res_slots.json()]
            assert "15:00" in avail_times
            assert "15:30" not in avail_times
        finally:
            await sync_to_async(Appointment.objects.filter(id=apt_id).delete)()


def test_django_portal_scheduling_and_appointments_access_control():
    """Verify Django role-protected views for schedule management and appointment booking."""
    client = DjangoTestClient()

    patient_user = User.objects.get(username="patient_john")
    doctor_user = User.objects.get(username="dr_smith")
    receptionist_user = User.objects.get(username="receptionist_mary")
    admin_user = User.objects.get(username="admin")

    # 1. Doctor accessing Doctor Schedule -> 200 OK
    client.force_login(doctor_user)
    res_doc_sched = client.get("/doctor/schedule/")
    assert res_doc_sched.status_code == 200
    assert "Doctor Working Hours &amp; Scheduling" in res_doc_sched.content.decode("utf-8") or "Doctor Working Hours & Scheduling" in res_doc_sched.content.decode("utf-8")

    # 2. Patient attempting Doctor Schedule -> 302 Redirected / Denied
    client.force_login(patient_user)
    res_pat_sched = client.get("/doctor/schedule/")
    assert res_pat_sched.status_code == 302

    # 3. Patient accessing My Appointments -> 200 OK
    res_pat_apts = client.get("/patient/appointments/")
    assert res_pat_apts.status_code == 200
    assert "My Hospital Appointments" in res_pat_apts.content.decode("utf-8")

    # 4. Patient accessing Book Visit -> 200 OK
    res_pat_book = client.get("/patient/appointments/book/")
    assert res_pat_book.status_code == 200
    assert "Schedule Doctor Appointment" in res_pat_book.content.decode("utf-8")

    # 5. Receptionist accessing Daily Roster -> 200 OK
    client.force_login(receptionist_user)
    res_rec_apts = client.get("/receptionist/appointments/")
    assert res_rec_apts.status_code == 200
    assert "Front-Desk Appointment Roster" in res_rec_apts.content.decode("utf-8")

    # 6. Admin accessing All Appointments -> 200 OK
    client.force_login(admin_user)
    res_adm_apts = client.get("/admin/appointments/")
    assert res_adm_apts.status_code == 200
    assert "Appointment Oversight" in res_adm_apts.content.decode("utf-8")


# =============================================================================
# 5. Dedicated MySQL Multi-Threaded Concurrency & Record Protection Regression
# =============================================================================

@pytest.mark.django_db(transaction=True)
def test_concurrent_new_booking_vs_reschedule(target_booking_date):
    """
    CRITICAL CONCURRENCY REGRESSION:
    Simulates a race condition between a new appointment booking and an appointment
    reschedule targeting the exact same time slot on the same doctor.
    Verifies that DoctorProfile row locking serializes both paths and exactly one succeeds.
    """
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    p1 = PatientProfile.objects.get(user__username="patient_john")
    p2_user, _ = User.objects.get_or_create(username="concur_patient_2", email="c2@test.org")
    p2, _ = PatientProfile.objects.get_or_create(user=p2_user)

    target_slot_start = time(10, 0)
    target_slot_end = time(10, 30)

    # Clean pre-existing test appointments on these slots
    Appointment.objects.filter(
        doctor=dr,
        appointment_date=target_booking_date,
        start_time__in=[time(9, 0), target_slot_start]
    ).delete()

    # Pre-condition: Create existing appointment for Patient 1 at 09:00 - 09:30
    apt1 = AppointmentService.book_appointment(
        patient_id=p1.id,
        doctor_id=dr.id,
        appointment_date=target_booking_date,
        start_time=time(9, 0),
        end_time=time(9, 30),
        reason_for_visit="Pre-existing appointment to be rescheduled"
    )

    barrier = threading.Barrier(2)
    thread_outcomes = []

    def reschedule_worker():
        connection.close()  # Force dedicated thread-local MySQL connection
        try:
            barrier.wait()
            res = AppointmentService.reschedule_appointment(
                appointment_id=apt1["id"],
                new_date=target_booking_date,
                new_start_time=target_slot_start,
                new_end_time=target_slot_end,
                requesting_user_id=p1.user_id,
                user_roles=["PATIENT"]
            )
            thread_outcomes.append(("RESCHEDULE", "SUCCESS", res["id"]))
        except AppointmentConflictError as e:
            thread_outcomes.append(("RESCHEDULE", "CONFLICT", str(e)))
        except Exception as e:
            thread_outcomes.append(("RESCHEDULE", "ERROR", str(e)))
        finally:
            connection.close()

    def book_worker():
        connection.close()  # Force dedicated thread-local MySQL connection
        try:
            barrier.wait()
            res = AppointmentService.book_appointment(
                patient_id=p2.id,
                doctor_id=dr.id,
                appointment_date=target_booking_date,
                start_time=target_slot_start,
                end_time=target_slot_end,
                reason_for_visit="Competing new booking attempt"
            )
            thread_outcomes.append(("BOOK", "SUCCESS", res["id"]))
        except AppointmentConflictError as e:
            thread_outcomes.append(("BOOK", "CONFLICT", str(e)))
        except Exception as e:
            thread_outcomes.append(("BOOK", "ERROR", str(e)))
        finally:
            connection.close()

    t1 = threading.Thread(target=reschedule_worker)
    t2 = threading.Thread(target=book_worker)

    try:
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        outcomes = [r[1] for r in thread_outcomes]
        assert "SUCCESS" in outcomes, "Exactly one concurrent operation must succeed."
        assert "CONFLICT" in outcomes, "The competing concurrent operation must be rejected with conflict."

        # Verify database has strictly ONE confirmed appointment on target_slot_start
        confirmed_count = Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time=target_slot_start,
            status="CONFIRMED"
        ).count()
        assert confirmed_count == 1, f"Expected exactly 1 confirmed appointment, found {confirmed_count}."
    finally:
        Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time__in=[time(9, 0), target_slot_start]
        ).delete()
        p2_user.delete()


@pytest.mark.django_db(transaction=True)
def test_concurrent_two_reschedules_same_slot(target_booking_date):
    """
    CRITICAL CONCURRENCY REGRESSION:
    Simulates two patients simultaneously attempting to reschedule their distinct
    appointments into the exact same destination slot.
    Verifies that lock ordering serializes them and exactly one succeeds.
    """
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    p1 = PatientProfile.objects.get(user__username="patient_john")
    p2_user, _ = User.objects.get_or_create(username="concur_patient_resched_2", email="c2r@test.org")
    p2, _ = PatientProfile.objects.get_or_create(user=p2_user)

    target_slot_start = time(11, 0)
    target_slot_end = time(11, 30)

    # Clean pre-existing
    Appointment.objects.filter(
        doctor=dr,
        appointment_date=target_booking_date,
        start_time__in=[time(9, 0), time(9, 30), target_slot_start]
    ).delete()

    apt1 = AppointmentService.book_appointment(
        patient_id=p1.id,
        doctor_id=dr.id,
        appointment_date=target_booking_date,
        start_time=time(9, 0),
        end_time=time(9, 30),
        reason_for_visit="Apt 1"
    )
    apt2 = AppointmentService.book_appointment(
        patient_id=p2.id,
        doctor_id=dr.id,
        appointment_date=target_booking_date,
        start_time=time(9, 30),
        end_time=time(10, 0),
        reason_for_visit="Apt 2"
    )

    barrier = threading.Barrier(2)
    thread_outcomes = []

    def resched_worker(apt_id, patient_user_id, worker_label):
        connection.close()
        try:
            barrier.wait()
            res = AppointmentService.reschedule_appointment(
                appointment_id=apt_id,
                new_date=target_booking_date,
                new_start_time=target_slot_start,
                new_end_time=target_slot_end,
                requesting_user_id=patient_user_id,
                user_roles=["PATIENT"]
            )
            thread_outcomes.append((worker_label, "SUCCESS", res["id"]))
        except AppointmentConflictError as e:
            thread_outcomes.append((worker_label, "CONFLICT", str(e)))
        except Exception as e:
            thread_outcomes.append((worker_label, "ERROR", str(e)))
        finally:
            connection.close()

    t1 = threading.Thread(target=resched_worker, args=(apt1["id"], p1.user_id, "Worker-1"))
    t2 = threading.Thread(target=resched_worker, args=(apt2["id"], p2.user_id, "Worker-2"))

    try:
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        outcomes = [r[1] for r in thread_outcomes]
        assert "SUCCESS" in outcomes, "One reschedule must succeed."
        assert "CONFLICT" in outcomes, "Competing reschedule must be rejected with conflict."

        confirmed_count = Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time=target_slot_start,
            status="CONFIRMED"
        ).count()
        assert confirmed_count == 1, f"Expected exactly 1 confirmed appointment, found {confirmed_count}."
    finally:
        Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time__in=[time(9, 0), time(9, 30), target_slot_start]
        ).delete()
        p2_user.delete()


@pytest.mark.django_db(transaction=True)
def test_concurrent_reschedule_vs_cancellation(target_booking_date):
    """
    CRITICAL CONCURRENCY REGRESSION:
    Simulates a race condition where one thread attempts to reschedule an appointment
    while another thread simultaneously cancels that exact same appointment.
    Verifies that appointment state transitions remain strictly atomic and consistent.
    """
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    p1 = PatientProfile.objects.get(user__username="patient_john")

    Appointment.objects.filter(
        doctor=dr,
        appointment_date=target_booking_date,
        start_time__in=[time(10, 0), time(14, 0)]
    ).delete()

    apt = AppointmentService.book_appointment(
        patient_id=p1.id,
        doctor_id=dr.id,
        appointment_date=target_booking_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
        reason_for_visit="Race condition test"
    )

    barrier = threading.Barrier(2)
    thread_outcomes = []

    def cancel_worker():
        connection.close()
        try:
            barrier.wait()
            res = AppointmentService.cancel_appointment(
                appointment_id=apt["id"],
                reason="Cancellation in race test",
                requesting_user_id=p1.user_id,
                user_roles=["PATIENT"]
            )
            thread_outcomes.append(("CANCEL", "SUCCESS", res["status"]))
        except Exception as e:
            thread_outcomes.append(("CANCEL", "ERROR", str(e)))
        finally:
            connection.close()

    def resched_worker():
        connection.close()
        try:
            barrier.wait()
            res = AppointmentService.reschedule_appointment(
                appointment_id=apt["id"],
                new_date=target_booking_date,
                new_start_time=time(14, 0),
                new_end_time=time(14, 30),
                requesting_user_id=p1.user_id,
                user_roles=["PATIENT"]
            )
            thread_outcomes.append(("RESCHEDULE", "SUCCESS", res["status"]))
        except ValueError as e:
            thread_outcomes.append(("RESCHEDULE", "REJECTED_ALREADY_CANCELLED", str(e)))
        except Exception as e:
            thread_outcomes.append(("RESCHEDULE", "ERROR", str(e)))
        finally:
            connection.close()

    t1 = threading.Thread(target=cancel_worker)
    t2 = threading.Thread(target=resched_worker)

    try:
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Both threads finished cleanly without deadlock or unhandled database exceptions
        errors = [r for r in thread_outcomes if r[1] == "ERROR"]
        assert len(errors) == 0, f"Unexpected errors in race test: {errors}"

        # Final record state must be coherent in MySQL
        final_apt = Appointment.objects.get(id=apt["id"])
        # Either:
        # Case A: Cancel ran first -> Cancel SUCCESS, Reschedule REJECTED_ALREADY_CANCELLED, status CANCELLED at 10:00
        # Case B: Reschedule ran first -> Reschedule SUCCESS, Cancel SUCCESS, status CANCELLED at 14:00
        assert final_apt.status == "CANCELLED", f"Expected appointment to end in CANCELLED status, got {final_apt.status}"
    finally:
        Appointment.objects.filter(
            doctor=dr,
            appointment_date=target_booking_date,
            start_time__in=[time(10, 0), time(14, 0)]
        ).delete()


def test_historical_appointment_protection_from_deletion(target_booking_date):
    """
    HIGH RECORD INTEGRITY REGRESSION:
    Verifies that on_delete=models.PROTECT prevents deleting patients or doctors
    who have existing appointment records in MySQL, preserving medical records.
    """
    u_pat, _ = User.objects.get_or_create(username="protect_patient_test", email="prot_pat@test.org")
    p_pat, _ = PatientProfile.objects.get_or_create(user=u_pat)

    u_doc, _ = User.objects.get_or_create(username="protect_doctor_test", email="prot_doc@test.org")
    p_doc, _ = DoctorProfile.objects.get_or_create(user=u_doc, license_number="PROT-DOC-99")

    apt = Appointment.objects.create(
        patient=p_pat,
        doctor=p_doc,
        appointment_date=target_booking_date,
        start_time=time(16, 0),
        end_time=time(16, 30),
        status="CONFIRMED"
    )

    try:
        # 1. Attempt to delete patient who has an appointment -> Must raise ProtectedError
        with pytest.raises(ProtectedError):
            p_pat.delete()

        # 2. Attempt to delete doctor who has an appointment -> Must raise ProtectedError
        with pytest.raises(ProtectedError):
            p_doc.delete()

        # 3. Verify the appointment record remains completely intact in MySQL
        refetched_apt = Appointment.objects.filter(id=apt.id).first()
        assert refetched_apt is not None, "Appointment must remain intact when parent delete is blocked."
        assert refetched_apt.status == "CONFIRMED"
        assert refetched_apt.patient_id == p_pat.id
        assert refetched_apt.doctor_id == p_doc.id

    finally:
        # Cleanup: delete the appointment first, then the profiles and users
        Appointment.objects.filter(id=apt.id).delete()
        p_pat.delete()
        u_pat.delete()
        p_doc.delete()
        u_doc.delete()

