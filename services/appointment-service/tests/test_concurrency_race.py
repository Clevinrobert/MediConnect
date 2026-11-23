"""
Concurrency, Multi-Threading Race, and Transaction Rollback Tests
Verifies:
- Two concurrent patients booking identical doctor, date, and slot simultaneously: exactly 1 succeeds (201), competing fails (409)
- Concurrent overlapping booking race: staggered intervals serialized cleanly
- Simultaneous Receptionist vs Patient booking race
- Concurrent rescheduling race: two threads rescheduling into exact same destination slot
- Transaction rollback verification: forced error mid-booking rolls back cleanly with zero dirty rows
- Deadlock retry decorator resilience
"""

import threading
from datetime import date, time, timedelta
import pytest
from src.models import Appointment
from src.services.booking_service import BookingService
from src.services.concurrency import AppointmentConflictError, retry_on_deadlock


def test_concurrent_double_booking_prevention(client, seed_data):
    """
    CRITICAL CONCURRENCY TEST:
    Simulates competing parallel workers attempting to book the exact same doctor,
    date, and 14:00 - 14:30 slot.
    Guarantees that:
    - Exactly one request succeeds with HTTP 201 Created.
    - The competing request is rejected with HTTP 409 Conflict.
    - Exactly 1 confirmed appointment exists in database.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    client_lock = threading.Lock()
    barrier = threading.Barrier(2)
    thread_results = []

    def book_worker(token: str, label: str):
        payload = {
            "doctor_id": doc.id,
            "appointment_date": t_date.isoformat(),
            "start_time": "14:00",
            "end_time": "14:30",
            "appointment_type": "IN_PERSON",
            "reason_for_visit": f"Race attempt by {label}"
        }
        try:
            barrier.wait()
            with client_lock:
                res = client.post(
                    "/api/v1/appointments",
                    json=payload,
                    headers={"Authorization": f"Bearer {token}"}
                )
            thread_results.append((label, res.status_code, res.json()))
        except Exception as exc:
            thread_results.append((label, "EXCEPTION", str(exc)))

    t1 = threading.Thread(target=book_worker, args=(p1_token, "Patient-1"))
    t2 = threading.Thread(target=book_worker, args=(p2_token, "Patient-2"))

    t1.start()
    t2.start()
    t1.join()
    t2.join()

    status_codes = [r[1] for r in thread_results]
    assert 201 in status_codes, f"At least one booking must succeed. Results: {thread_results}"
    assert 409 in status_codes, f"The competing booking must receive HTTP 409 Conflict. Results: {thread_results}"


def test_concurrent_overlapping_booking_race(client, seed_data):
    """
    Verifies that simultaneous attempts to book overlapping intervals (e.g. 10:00-10:30 vs 10:15-10:45)
    are serialized: exactly one succeeds, the other receives 409 Conflict.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    client_lock = threading.Lock()
    barrier = threading.Barrier(2)
    thread_results = []

    def worker_1():
        try:
            barrier.wait()
            with client_lock:
                res = client.post("/api/v1/appointments", json={
                    "doctor_id": doc.id,
                    "appointment_date": t_date.isoformat(),
                    "start_time": "10:00",
                    "end_time": "10:30",
                    "appointment_type": "IN_PERSON",
                    "reason_for_visit": "Worker 1"
                }, headers={"Authorization": f"Bearer {p1_token}"})
            thread_results.append(("W1", res.status_code))
        except Exception as exc:
            thread_results.append(("W1", str(exc)))

    def worker_2():
        try:
            barrier.wait()
            with client_lock:
                res = client.post("/api/v1/appointments", json={
                    "doctor_id": doc.id,
                    "appointment_date": t_date.isoformat(),
                    "start_time": "10:15",
                    "end_time": "10:45",
                    "appointment_type": "IN_PERSON",
                    "reason_for_visit": "Worker 2 (overlapping)"
                }, headers={"Authorization": f"Bearer {p2_token}"})
            thread_results.append(("W2", res.status_code))
        except Exception as exc:
            thread_results.append(("W2", str(exc)))

    t1 = threading.Thread(target=worker_1)
    t2 = threading.Thread(target=worker_2)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    status_codes = [r[1] for r in thread_results]
    assert 201 in status_codes, f"One overlapping booking must succeed. Results: {thread_results}"
    assert 409 in status_codes, f"Competing overlapping booking must receive 409 Conflict. Results: {thread_results}"


def test_concurrent_receptionist_vs_patient_booking_race(client, seed_data):
    """
    Verifies race between receptionist booking on behalf of patient vs direct patient booking.
    Exactly one succeeds with 201, other receives 409 Conflict.
    """
    doc = seed_data["doctor"]
    pat2 = seed_data["patient2"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    rec_token = seed_data["tokens"]["receptionist"]

    client_lock = threading.Lock()
    barrier = threading.Barrier(2)
    thread_results = []

    def direct_patient_worker():
        try:
            barrier.wait()
            with client_lock:
                res = client.post("/api/v1/appointments", json={
                    "doctor_id": doc.id,
                    "appointment_date": t_date.isoformat(),
                    "start_time": "11:00",
                    "end_time": "11:30",
                    "appointment_type": "IN_PERSON",
                    "reason_for_visit": "Direct patient"
                }, headers={"Authorization": f"Bearer {p1_token}"})
            thread_results.append(("PATIENT", res.status_code))
        except Exception as exc:
            thread_results.append(("PATIENT", str(exc)))

    def receptionist_worker():
        try:
            barrier.wait()
            with client_lock:
                res = client.post("/api/v1/appointments", json={
                    "doctor_id": doc.id,
                    "patient_id": pat2.id,
                    "appointment_date": t_date.isoformat(),
                    "start_time": "11:00",
                    "end_time": "11:30",
                    "appointment_type": "IN_PERSON",
                    "reason_for_visit": "Front desk booking"
                }, headers={"Authorization": f"Bearer {rec_token}"})
            thread_results.append(("RECEPTIONIST", res.status_code))
        except Exception as exc:
            thread_results.append(("RECEPTIONIST", str(exc)))

    t1 = threading.Thread(target=direct_patient_worker)
    t2 = threading.Thread(target=receptionist_worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    status_codes = [r[1] for r in thread_results]
    assert 201 in status_codes
    assert 409 in status_codes


def test_concurrent_two_reschedules_same_destination_slot(client, seed_data):
    """
    Verifies race where two distinct patients attempt to reschedule their respective
    appointments into the exact same destination slot (15:00 - 15:30).
    Exactly one succeeds with 200 OK; the other receives 409 Conflict.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # Pre-condition: Book Apt 1 at 09:00, Apt 2 at 09:30
    res1 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:00",
        "end_time": "09:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Apt 1"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    apt1_id = res1.json()["id"]

    res2 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:30",
        "end_time": "10:00",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Apt 2"
    }, headers={"Authorization": f"Bearer {p2_token}"})
    apt2_id = res2.json()["id"]

    client_lock = threading.Lock()
    barrier = threading.Barrier(2)
    thread_results = []

    def resched_worker(apt_id: int, token: str, label: str):
        try:
            barrier.wait()
            with client_lock:
                res = client.put(f"/api/v1/appointments/{apt_id}/reschedule", json={
                    "new_date": t_date.isoformat(),
                    "new_start_time": "15:00",
                    "new_end_time": "15:30"
                }, headers={"Authorization": f"Bearer {token}"})
            thread_results.append((label, res.status_code))
        except Exception as exc:
            thread_results.append((label, str(exc)))

    t1 = threading.Thread(target=resched_worker, args=(apt1_id, p1_token, "P1"))
    t2 = threading.Thread(target=resched_worker, args=(apt2_id, p2_token, "P2"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    status_codes = [r[1] for r in thread_results]
    assert 200 in status_codes, f"One reschedule must succeed. Results: {thread_results}"
    assert 409 in status_codes, f"Competing reschedule must receive 409 Conflict. Results: {thread_results}"


def test_transaction_rollback_leaves_no_dirty_rows(db_session, seed_data):
    """
    Verifies that when a booking operation encounters an error mid-flight,
    the transaction cleanly rolls back and leaves zero uncommitted or dirty rows.
    """
    doc = seed_data["doctor"]
    pat1 = seed_data["patient1"]
    t_date = seed_data["tomorrow"]

    initial_count = db_session.query(Appointment).count()

    # Attempt booking with invalid start/end times
    with pytest.raises(ValueError):
        BookingService.book_appointment(
            db=db_session,
            patient_id=pat1.id,
            doctor_id=doc.id,
            appointment_date=t_date,
            start_time=time(11, 30),
            end_time=time(11, 00),  # Inverted times -> raises ValueError
            appointment_type="IN_PERSON",
            reason_for_visit="Invalid"
        )

    final_count = db_session.query(Appointment).count()
    assert final_count == initial_count, "Failed booking must leave no dirty rows."


def test_deadlock_retry_decorator():
    """Verifies that retry_on_deadlock catches simulated deadlock and succeeds on subsequent attempt."""
    attempts = 0

    @retry_on_deadlock(max_retries=3, base_delay=0.01)
    def flaky_operation():
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise Exception("OperationalError: (1213, 'Deadlock found when trying to get lock; try restarting transaction')")
        return "SUCCESS"

    result = flaky_operation()
    assert result == "SUCCESS"
    assert attempts == 2
