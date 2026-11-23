"""
Appointment Booking & Double-Booking Prevention Tests
Verifies:
- Patient booking
- Receptionist booking on behalf of patient
- Rejection of invalid types, past dates, time ordering
- Rejection of booking outside working shifts, during breaks, on holidays
- Rejection of booking doctor in inactive department
- Patient conflict prevention
- Double-booking conflict rejection (409)
"""

from datetime import date, timedelta


def test_patient_books_available_slot(client, seed_data):
    """Verifies patient can book an available slot with 201 Created."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "11:00",
        "end_time": "11:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Persistent headache"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "CONFIRMED"
    assert data["start_time"] == "11:00"
    assert data["end_time"] == "11:30"
    assert data["reason_for_visit"] == "Persistent headache"
    assert data["patient_name"] == "patient_john"


def test_receptionist_books_on_behalf_of_patient(client, seed_data):
    """Verifies receptionist can book on behalf of patient by supplying patient_id."""
    doc = seed_data["doctor"]
    pat2 = seed_data["patient2"]
    t_date = seed_data["tomorrow"]
    rec_token = seed_data["tokens"]["receptionist"]

    payload = {
        "doctor_id": doc.id,
        "patient_id": pat2.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "11:30",
        "end_time": "12:00",
        "appointment_type": "TELEHEALTH",
        "reason_for_visit": "Follow up consultation"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {rec_token}"})
    assert res.status_code == 201
    data = res.json()
    assert data["patient_id"] == pat2.id
    assert data["appointment_type"] == "TELEHEALTH"


def test_double_booking_same_slot_rejected(client, seed_data):
    """Verifies that attempting to book an already occupied slot is rejected with 409 Conflict."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # 1. Patient 1 books 14:00 - 14:30
    payload1 = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "14:00",
        "end_time": "14:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "First booking"
    }
    res1 = client.post("/api/v1/appointments", json=payload1, headers={"Authorization": f"Bearer {p1_token}"})
    assert res1.status_code == 201

    # 2. Patient 2 attempts booking same slot -> must fail with 409
    payload2 = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "14:00",
        "end_time": "14:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Competing booking attempt"
    }
    res2 = client.post("/api/v1/appointments", json=payload2, headers={"Authorization": f"Bearer {p2_token}"})
    assert res2.status_code == 409
    assert "already been booked" in res2.json()["detail"].lower()


def test_booking_during_break_rejected(client, seed_data):
    """Verifies that booking during lunch break (13:00 - 14:00) is rejected with 409 Conflict."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "13:00",
        "end_time": "13:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Lunch slot attempt"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res.status_code == 409
    assert "break" in res.json()["detail"].lower()


def test_booking_outside_working_hours_rejected(client, seed_data):
    """Verifies that booking outside doctor's shift (e.g. 20:00) is rejected with 409 Conflict."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "20:00",
        "end_time": "20:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Late night attempt"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res.status_code == 409
    assert "working hours" in res.json()["detail"].lower()


def test_booking_on_doctor_holiday_rejected(client, seed_data):
    """Verifies that booking on a doctor's holiday is rejected with 409 Conflict."""
    doc = seed_data["doctor"]
    h_date = seed_data["future_holiday_date"]
    p1_token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": h_date.isoformat(),
        "start_time": "10:00",
        "end_time": "10:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Holiday attempt"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res.status_code == 409
    assert "holiday" in res.json()["detail"].lower()


def test_booking_doctor_in_inactive_department_rejected(client, seed_data):
    """Verifies that booking a doctor assigned to an inactive department is rejected with 400 Bad Request."""
    doc_inact = seed_data["doctor_inactive_dept"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc_inact.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "10:00",
        "end_time": "10:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Inactive department test"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res.status_code == 400
    assert "inactive" in res.json()["detail"].lower()


def test_booking_past_date_rejected(client, seed_data):
    """Verifies that booking for a past date is rejected with 400 Bad Request."""
    doc = seed_data["doctor"]
    yesterday = date.today() - timedelta(days=1)
    p1_token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": yesterday.isoformat(),
        "start_time": "10:00",
        "end_time": "10:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Past booking"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res.status_code == 400
    assert "past" in res.json()["detail"].lower()


def test_booking_invalid_time_order_rejected(client, seed_data):
    """Verifies that booking where start_time >= end_time is rejected with 400 Bad Request."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "11:30",
        "end_time": "11:00",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Inverted times"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {p1_token}"})
    assert res.status_code == 400
    assert "precede" in res.json()["detail"].lower()

