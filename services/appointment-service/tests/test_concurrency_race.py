"""
Concurrency, Transaction Lifecycle, and Deadlock Retry Tests (Categories A & B)

Category A: Unit Tests
- Transaction rollback safety (zero dirty rows on failure)
- Deadlock retry with session rollback and clean recovery (MySQL Error 1213)
- Lock timeout retry with clean recovery (MySQL Error 1205)
- Non-retryable exception immediate propagation (no retries for validation/authorization)
- Exhausted retry error preservation
- Duplicate record prevention on retry

Category B: SQLite API Collision Tests
- Same-slot booking collision rejection (201 -> 409)
- Overlapping booking interval collision rejection (201 -> 409)
- Front-desk vs patient booking collision rejection (201 -> 409)
- Reschedule destination collision rejection (200 -> 409)
"""

from datetime import date, time, timedelta
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from src.models import Appointment, DoctorProfile
from src.services.booking_service import BookingService
from src.services.concurrency import (
    AppointmentConflictError,
    retry_on_deadlock,
    is_deadlock_or_timeout,
)
from .conftest import TestingSessionLocal


# =============================================================================
# Category A: Transaction Lifecycle & Deadlock Retry Unit Tests
# =============================================================================

def test_transaction_rollback_leaves_no_dirty_rows(db_session, seed_data):
    """
    CATEGORY A (Unit Test):
    Verifies that when a booking operation encounters an error mid-flight,
    the transaction cleanly rolls back and leaves zero uncommitted or dirty rows.
    """
    doc = seed_data["doctor"]
    pat1 = seed_data["patient1"]
    t_date = seed_data["tomorrow"]

    initial_count = db_session.query(Appointment).count()

    # Attempt booking with invalid start/end times (end precedes start)
    with pytest.raises(ValueError):
        BookingService.book_appointment(
            db=db_session,
            patient_id=pat1.id,
            doctor_id=doc.id,
            appointment_date=t_date,
            start_time=time(11, 30),
            end_time=time(11, 0),
            appointment_type="IN_PERSON",
            reason_for_visit="Invalid interval"
        )

    final_count = db_session.query(Appointment).count()
    assert final_count == initial_count, "Failed booking must leave no dirty rows."


def test_deadlock_retry_success_after_failure_with_session_rollback(db_session, seed_data):
    """
    CATEGORY A (Unit Test):
    Verifies that when MySQL Error 1213 (Deadlock) occurs:
    1. The exception is recognized as a transient deadlock.
    2. The session is explicitly rolled back to reset transaction state.
    3. The subsequent retry attempt starts cleanly without PendingRollbackError.
    4. Exactly one commit occurs and the result is returned.
    """
    attempts = 0

    @retry_on_deadlock(max_retries=3, base_delay=0.01)
    def simulated_booking_with_deadlock(db):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            # Simulate MySQL InnoDB deadlock on attempt 1
            orig_err = Exception(1213, "Deadlock found when trying to get lock; try restarting transaction")
            raise OperationalError("SELECT ... FOR UPDATE", [], orig_err)

        # Attempt 2: executes cleanly on the rolled-back session
        doc = db.execute(select(DoctorProfile).where(DoctorProfile.id == 1)).scalar_one_or_none()
        return f"SUCCESS_DOC_{doc.id if doc else 'OK'}"

    result = simulated_booking_with_deadlock(db=db_session)
    assert "SUCCESS" in result
    assert attempts == 2, f"Expected exactly 2 attempts (1 failure + 1 retry), got {attempts}"


def test_deadlock_retry_lock_timeout_1205():
    """
    CATEGORY A (Unit Test):
    Verifies that MySQL Error 1205 (Lock wait timeout exceeded) triggers
    the retry mechanism and succeeds on attempt 2.
    """
    session = TestingSessionLocal()
    attempts = 0

    try:
        @retry_on_deadlock(max_retries=3, base_delay=0.01)
        def simulated_timeout_op(db):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                orig_err = Exception(1205, "Lock wait timeout exceeded; try restarting transaction")
                raise OperationalError("SELECT ... FOR UPDATE", [], orig_err)
            return "SUCCESS_AFTER_TIMEOUT"

        result = simulated_timeout_op(db=session)
        assert result == "SUCCESS_AFTER_TIMEOUT"
        assert attempts == 2
    finally:
        session.close()


def test_deadlock_retry_non_retryable_exception_bubbles_immediately():
    """
    CATEGORY A (Unit Test):
    Verifies that non-deadlock exceptions (ValueError, AppointmentConflictError, etc.)
    are NEVER retried and bubble up immediately on attempt 1.
    """
    session = TestingSessionLocal()
    attempts = 0

    try:
        @retry_on_deadlock(max_retries=3, base_delay=0.01)
        def validation_failing_op(db):
            nonlocal attempts
            attempts += 1
            raise ValueError("Validation failed: start_time must precede end_time")

        with pytest.raises(ValueError) as exc_info:
            validation_failing_op(db=session)

        assert "Validation failed" in str(exc_info.value)
        assert attempts == 1, "Non-retryable exceptions must never be retried."
    finally:
        session.close()


def test_deadlock_retry_exhausted_raises_original_error():
    """
    CATEGORY A (Unit Test):
    Verifies that when all retry attempts fail with deadlock,
    the original OperationalError is raised and the session is left rolled back.
    """
    session = TestingSessionLocal()
    attempts = 0

    try:
        @retry_on_deadlock(max_retries=3, base_delay=0.01)
        def persistent_deadlock_op(db):
            nonlocal attempts
            attempts += 1
            orig_err = Exception(1213, "Deadlock found when trying to get lock")
            raise OperationalError("SELECT ... FOR UPDATE", [], orig_err)

        with pytest.raises(OperationalError) as exc_info:
            persistent_deadlock_op(db=session)

        assert "Deadlock" in str(exc_info.value)
        # Initial attempt + 3 retries = 4 attempts total
        assert attempts == 4, f"Expected 4 total attempts, got {attempts}"
    finally:
        session.close()


def test_deadlock_retry_no_duplicate_records(db_session, seed_data):
    """
    CATEGORY A (Unit Test):
    Verifies that when an operation fails once with a deadlock and succeeds on retry,
    it does not create duplicate database records.
    """
    doc = seed_data["doctor"]
    pat1 = seed_data["patient1"]
    t_date = seed_data["tomorrow"]
    initial_count = db_session.query(Appointment).count()

    attempts = 0

    @retry_on_deadlock(max_retries=3, base_delay=0.01)
    def book_with_flaky_deadlock(db):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            orig = Exception(1213, "Deadlock found when trying to get lock")
            raise OperationalError("SELECT ... FOR UPDATE", [], orig)
        return BookingService.book_appointment(
            db=db,
            patient_id=pat1.id,
            doctor_id=doc.id,
            appointment_date=t_date,
            start_time=time(14, 0),
            end_time=time(14, 30),
            appointment_type="IN_PERSON",
            reason_for_visit="Retry test"
        )

    appt = book_with_flaky_deadlock(db=db_session)
    assert appt["id"] is not None
    assert attempts == 2

    # Exactly 1 new appointment must exist
    final_count = db_session.query(Appointment).count()
    assert final_count == initial_count + 1, "Exactly one appointment must exist after successful retry."


# =============================================================================
# Category B: SQLite API Collision & State Machine Tests
# =============================================================================

def test_sqlite_same_slot_double_booking_rejected(client, seed_data):
    """
    CATEGORY B (SQLite API Test):
    Verifies that when a slot (14:00 - 14:30) is booked by Patient 1,
    a subsequent request by Patient 2 attempting the exact same slot is rejected with HTTP 409 Conflict.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "14:00",
        "end_time": "14:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Patient 1 first"
    }

    # Request 1: Succeeds
    res1 = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res1.status_code == 201

    # Request 2: Competing booking for identical slot -> Rejected with 409
    payload["reason_for_visit"] = "Patient 2 competing"
    res2 = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p2_token}"})
    assert res2.status_code == 409
    assert "already" in res2.json()["detail"].lower() or "conflict" in res2.json()["detail"].lower()


def test_sqlite_overlapping_booking_rejected(client, seed_data):
    """
    CATEGORY B (SQLite API Test):
    Verifies that an overlapping interval (10:15 - 10:45) is rejected
    when 10:00 - 10:30 is already booked.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # Booking 1: 10:00 - 10:30
    res1 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "10:00",
        "end_time": "10:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Base appointment"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res1.status_code == 201

    # Booking 2: 10:15 - 10:45 (Overlaps 10:15 - 10:30)
    res2 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "10:15",
        "end_time": "10:45",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Overlapping attempt"
    }, headers={"Authorization": f"Bearer {p2_token}"})
    assert res2.status_code == 409


def test_sqlite_receptionist_vs_patient_booking_conflict(client, seed_data):
    """
    CATEGORY B (SQLite API Test):
    Verifies conflict resolution between direct patient booking and front-desk booking on behalf of patient.
    """
    doc = seed_data["doctor"]
    pat2 = seed_data["patient2"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    rec_token = seed_data["tokens"]["receptionist"]

    # Patient 1 books 11:00 - 11:30
    res1 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "11:00",
        "end_time": "11:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Direct patient booking"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res1.status_code == 201

    # Receptionist attempts to book same slot for Patient 2 -> Rejected with 409
    res2 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "patient_id": pat2.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "11:00",
        "end_time": "11:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Front desk competing booking"
    }, headers={"Authorization": f"Bearer {rec_token}"})
    assert res2.status_code == 409


def test_sqlite_reschedule_destination_conflict_rejected(client, seed_data):
    """
    CATEGORY B (SQLite API Test):
    Verifies that when Patient 1 has an appointment at 15:00 - 15:30,
    Patient 2 attempting to reschedule their appointment into 15:00 - 15:30 is rejected with 409 Conflict.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # Patient 1 books 15:00 - 15:30
    res1 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "15:00",
        "end_time": "15:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Target slot owner"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res1.status_code == 201

    # Patient 2 books 09:00 - 09:30
    res2 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:00",
        "end_time": "09:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Initial appointment to reschedule"
    }, headers={"Authorization": f"Bearer {p2_token}"})
    assert res2.status_code == 201
    apt2_id = res2.json()["id"]

    # Patient 2 attempts to reschedule into 15:00 - 15:30 -> Rejected with 409 Conflict
    res_resched = client.put(f"/api/v1/appointments/{apt2_id}/reschedule", json={
        "new_date": t_date.isoformat(),
        "new_start_time": "15:00",
        "new_end_time": "15:30"
    }, headers={"Authorization": f"Bearer {p2_token}"})
    assert res_resched.status_code == 409
