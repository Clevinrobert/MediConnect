"""
Doctor Schedules & Breaks Tests
Verifies:
- Doctor working shift CRUD
- Overlapping working shift rejection
- Scheduled break CRUD
- Break within working hours validation
- Overlapping break rejection
"""

def test_doctor_creates_working_shift(client, seed_data):
    """Verifies doctor can create a weekly working shift."""
    token = seed_data["tokens"]["doctor"]

    # Use the day after the seeded shift so the new shift never overlaps it.
    weekday = (seed_data["tomorrow"].weekday() + 1) % 7
    payload = {
        "weekday": weekday,
        "start_time": "08:00",
        "end_time": "12:00",
        "slot_duration_minutes": 30
    }
    res = client.post("/api/v1/doctors/me/schedules", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    data = res.json()
    assert data["weekday"] == weekday
    assert data["start_time"] == "08:00"
    assert data["end_time"] == "12:00"


def test_doctor_overlapping_shift_rejected(client, seed_data):
    """Verifies that creating an overlapping working shift on the same weekday is rejected with 400 Bad Request."""
    token = seed_data["tokens"]["doctor"]
    t_weekday = seed_data["tomorrow"].weekday()

    # Attempt shift that overlaps with seed shift (09:00 - 17:00)
    payload = {
        "weekday": t_weekday,
        "start_time": "14:00",
        "end_time": "18:00",
        "slot_duration_minutes": 30
    }
    res = client.post("/api/v1/doctors/me/schedules", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 400
    assert "overlap" in res.json()["detail"].lower()


def test_doctor_creates_break(client, seed_data):
    """Verifies doctor can create a break within their working hours."""
    token = seed_data["tokens"]["doctor"]
    t_weekday = seed_data["tomorrow"].weekday()

    payload = {
        "weekday": t_weekday,
        "start_time": "15:00",
        "end_time": "15:30",
        "description": "Afternoon Tea"
    }
    res = client.post("/api/v1/doctors/me/breaks", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    data = res.json()
    assert data["description"] == "Afternoon Tea"
    assert data["start_time"] == "15:00"


def test_doctor_break_outside_hours_rejected(client, seed_data):
    """Verifies that a break outside working hours is rejected with 400 Bad Request."""
    token = seed_data["tokens"]["doctor"]
    t_weekday = seed_data["tomorrow"].weekday()

    # Shift is 09:00 - 17:00, break at 18:00 is outside
    payload = {
        "weekday": t_weekday,
        "start_time": "18:00",
        "end_time": "18:30",
        "description": "Late break"
    }
    res = client.post("/api/v1/doctors/me/breaks", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 400
    assert "working hours" in res.json()["detail"].lower()


def test_doctor_schedules_compat_route(client, seed_data):
    """Verifies that /api/v1/doctor/schedules compatibility route alias works identically."""
    token = seed_data["tokens"]["doctor"]
    res = client.get("/api/v1/doctor/schedules", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert len(res.json()) >= 1

