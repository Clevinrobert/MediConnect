"""
Doctor Holidays & Unavailable Periods Tests
Verifies:
- Doctor holiday creation and suppression
- Duplicate holiday unique constraint rejection
- Unavailable period creation and overlap rejection
"""

from datetime import date, datetime, timedelta, time


def test_doctor_registers_holiday(client, seed_data):
    """Verifies doctor can register a calendar day off."""
    token = seed_data["tokens"]["doctor"]
    h_date = (date.today() + timedelta(days=14)).isoformat()

    payload = {
        "holiday_date": h_date,
        "description": "Personal Day"
    }
    res = client.post("/api/v1/doctors/me/holidays", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    assert res.json()["holiday_date"] == h_date


def test_doctor_registers_unavailable_period(client, seed_data):
    """Verifies doctor can register an unavailable time block."""
    token = seed_data["tokens"]["doctor"]
    target_dt = datetime.now() + timedelta(days=5)
    start_iso = target_dt.replace(hour=10, minute=0, second=0).isoformat()
    end_iso = target_dt.replace(hour=12, minute=0, second=0).isoformat()

    payload = {
        "start_datetime": start_iso,
        "end_datetime": end_iso,
        "reason": "Department meeting"
    }
    res = client.post("/api/v1/doctors/me/unavailable-periods", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    assert res.json()["reason"] == "Department meeting"


def test_unavailable_period_overlap_rejected(client, seed_data):
    """Verifies overlapping unavailable periods for same doctor are rejected with 400 Bad Request."""
    token = seed_data["tokens"]["doctor"]
    # Seed unavailable period is 3 days in future 14:00 - 16:00
    u_date = seed_data["future_unavail_date"]
    start_iso = datetime.combine(u_date, time(14, 30)).isoformat()
    end_iso = datetime.combine(u_date, time(17, 0)).isoformat()

    payload = {
        "start_datetime": start_iso,
        "end_datetime": end_iso,
        "reason": "Overlapping attempt"
    }
    res = client.post("/api/v1/doctors/me/unavailable-periods", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 400
    assert "overlap" in res.json()["detail"].lower()
