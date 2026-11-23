"""
Doctor Slot Generation Engine Tests
Verifies real-time bookable slot calculation:
- Working shift interval generation
- Past slot suppression
- Lunch break exclusion (13:00 - 14:00)
- Declared holiday full-day suppression
- Unavailable period suppression
- Inactive department suppression
- Active booking exclusion
"""

from datetime import date, timedelta
from src.services.slot_service import SlotService


def test_slot_generation_regular_shifts_and_break_exclusion(client, seed_data):
    """
    Verifies that slots are calculated in 30-min intervals and lunch break (13:00-14:00)
    is cleanly excluded from bookable slots.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]

    res = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={t_date.isoformat()}")
    assert res.status_code == 200
    slots = res.json()
    assert len(slots) > 0

    times = [s["start_time"] for s in slots]
    # Working shift is 09:00 - 17:00
    assert "09:00" in times
    assert "10:00" in times
    assert "12:30" in times
    assert "14:00" in times
    assert "16:30" in times

    # Break is 13:00 - 14:00 -> MUST BE EXCLUDED
    assert "13:00" not in times
    assert "13:30" not in times


def test_slot_generation_holiday_suppression(client, seed_data):
    """Verifies that declaring a doctor holiday completely suppresses all slots for that date."""
    doc = seed_data["doctor"]
    h_date = seed_data["future_holiday_date"]

    res = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={h_date.isoformat()}")
    assert res.status_code == 200
    slots = res.json()
    assert len(slots) == 0, "No slots must be generated on a doctor holiday."


def test_slot_generation_unavailable_period_suppression(client, seed_data):
    """Verifies that an unavailable period blocks overlapping slots."""
    doc = seed_data["doctor"]
    u_date = seed_data["future_unavail_date"]

    res = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={u_date.isoformat()}")
    assert res.status_code == 200
    slots = res.json()

    times = [s["start_time"] for s in slots]
    # Unavailable interval is 14:00 - 16:00
    assert "14:00" not in times
    assert "14:30" not in times
    assert "15:00" not in times
    assert "15:30" not in times


def test_slot_generation_inactive_department_suppression(client, seed_data):
    """Verifies that doctors assigned to inactive departments yield zero bookable slots."""
    doc_inact = seed_data["doctor_inactive_dept"]
    t_date = seed_data["tomorrow"]

    res = client.get(f"/api/v1/doctors/{doc_inact.id}/available-slots?date={t_date.isoformat()}")
    assert res.status_code == 200
    slots = res.json()
    assert len(slots) == 0, "Doctors in inactive departments must never expose slots."


def test_slot_generation_past_date_returns_empty(client, seed_data):
    """Verifies that past dates immediately return an empty slot list."""
    doc = seed_data["doctor"]
    yesterday = date.today() - timedelta(days=1)

    res = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={yesterday.isoformat()}")
    assert res.status_code == 200
    slots = res.json()
    assert len(slots) == 0


def test_slot_generation_active_booking_exclusion(client, seed_data):
    """Verifies that an active confirmed appointment is excluded from subsequent available slot queries."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    pat_token = seed_data["tokens"]["patient1"]

    # 1. Verify 10:00 is initially available
    res1 = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={t_date.isoformat()}")
    assert "10:00" in [s["start_time"] for s in res1.json()]

    # 2. Book 10:00 - 10:30
    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "10:00",
        "end_time": "10:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Checkup"
    }
    res_book = client.post(
        "/api/v1/appointments",
        json=payload,
        headers={"Authorization": f"Bearer {pat_token}"}
    )
    assert res_book.status_code == 201

    # 3. Verify 10:00 is now excluded
    res2 = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={t_date.isoformat()}")
    assert "10:00" not in [s["start_time"] for s in res2.json()]
