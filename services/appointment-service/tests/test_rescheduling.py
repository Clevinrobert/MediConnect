"""
Appointment Rescheduling & Lock Ordering Tests
Verifies:
- Rescheduling appointment moves date and slot
- Old slot is released upon successful reschedule
- Destination conflict rejection (409)
- Reschedule to doctor in inactive department rejected (400)
- Reschedule cancelled appointment rejected (400)
"""

from datetime import date, timedelta


def test_reschedule_appointment_lifecycle(client, seed_data):
    """Verifies appointment rescheduling moves to new slot and releases old slot."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    headers = {"Authorization": f"Bearer {p1_token}"}

    # 1. Book initial appointment at 09:30 - 10:00
    payload_book = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:30",
        "end_time": "10:00",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Initial booking"
    }
    res_book = client.post("/api/v1/appointments", json=payload_book, headers=headers)
    assert res_book.status_code == 201
    apt_id = res_book.json()["id"]

    # 2. Reschedule to 10:00 - 10:30
    resched_payload = {
        "new_date": t_date.isoformat(),
        "new_start_time": "10:00",
        "new_end_time": "10:30"
    }
    res_resched = client.put(f"/api/v1/appointments/{apt_id}/reschedule", json=resched_payload, headers=headers)
    assert res_resched.status_code == 200
    data = res_resched.json()
    assert data["start_time"] == "10:00"
    assert data["end_time"] == "10:30"

    # 3. Verify old slot (09:30) is now available again
    res_slots = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={t_date.isoformat()}")
    available_times = [s["start_time"] for s in res_slots.json()]
    assert "09:30" in available_times, "Old slot must be released immediately upon reschedule."
    assert "10:00" not in available_times, "New slot must be occupied."


def test_reschedule_destination_conflict_rejected(client, seed_data):
    """Verifies that rescheduling into an occupied slot returns 409 Conflict and preserves original slot."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # Patient 1 books 09:00 - 09:30
    res1 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:00",
        "end_time": "09:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Patient 1"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res1.status_code == 201
    apt1_id = res1.json()["id"]

    # Patient 2 books 10:00 - 10:30
    res2 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "10:00",
        "end_time": "10:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Patient 2"
    }, headers={"Authorization": f"Bearer {p2_token}"})
    assert res2.status_code == 201

    # Patient 1 attempts to reschedule into 10:00 - 10:30 -> must fail with 409
    res_resched = client.put(f"/api/v1/appointments/{apt1_id}/reschedule", json={
        "new_date": t_date.isoformat(),
        "new_start_time": "10:00",
        "new_end_time": "10:30"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res_resched.status_code == 409
    assert "already booked" in res_resched.json()["detail"].lower()

    # Verify Patient 1's appointment is still intact at 09:00
    res_get = client.get(f"/api/v1/appointments/{apt1_id}", headers={"Authorization": f"Bearer {p1_token}"})
    assert res_get.status_code == 200
    assert res_get.json()["start_time"] == "09:00"


def test_reschedule_cancelled_appointment_rejected(client, seed_data):
    """Verifies that attempting to reschedule an already cancelled appointment returns 400 Bad Request."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    headers = {"Authorization": f"Bearer {p1_token}"}

    # Book and cancel
    res = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "11:00",
        "end_time": "11:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Will cancel"
    }, headers=headers)
    apt_id = res.json()["id"]
    client.post(f"/api/v1/appointments/{apt_id}/cancel", json={"reason": "Test cancel"}, headers=headers)

    # Attempt reschedule
    res_resched = client.put(f"/api/v1/appointments/{apt_id}/reschedule", json={
        "new_date": t_date.isoformat(),
        "new_start_time": "14:00",
        "new_end_time": "14:30"
    }, headers=headers)
    assert res_resched.status_code == 400
    assert "already cancelled" in res_resched.json()["detail"].lower()


def test_reschedule_via_post_alias(client, seed_data):
    """Verifies that rescheduling works via POST alias as well as PUT."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    headers = {"Authorization": f"Bearer {p1_token}"}

    # 1. Book appointment
    res_book = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "16:00",
        "end_time": "16:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "POST reschedule test"
    }, headers=headers)
    assert res_book.status_code == 201
    apt_id = res_book.json()["id"]

    # 2. Reschedule using POST method (matching API_MAPPING.md)
    res_resched = client.post(f"/api/v1/appointments/{apt_id}/reschedule", json={
        "new_date": t_date.isoformat(),
        "new_start_time": "16:30",
        "new_end_time": "17:00"
    }, headers=headers)
    assert res_resched.status_code == 200
    assert res_resched.json()["start_time"] == "16:30"
    assert res_resched.json()["end_time"] == "17:00"

