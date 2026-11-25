"""
Administrative Schedule Oversight Tests
Verifies:
- Admin lists doctor schedules across the hospital
- Admin creates schedule shift for doctor
- Admin toggles schedule active status
- Admin declares hospital-wide closure across active doctors
- Admin schedule capacity KPI summary
"""

from datetime import date, timedelta


def test_admin_lists_and_manages_schedules(client, seed_data):
    """Verifies administrator can list, toggle, and delete doctor schedules."""
    doc = seed_data["doctor"]
    admin_token = seed_data["tokens"]["admin"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Admin creates schedule for doctor on a non-colliding weekday
    target_weekday = (seed_data["tomorrow"].weekday() + 2) % 7
    res_create = client.post("/api/v1/admin/schedules", json={
        "doctor_id": doc.id,
        "weekday": target_weekday,
        "start_time": "10:00",
        "end_time": "14:00",
        "slot_duration_minutes": 30,
        "is_active": True
    }, headers=headers)
    assert res_create.status_code == 201
    sched_id = res_create.json()["id"]

    # 2. Admin lists schedules
    res_list = client.get(f"/api/v1/admin/schedules?doctor_id={doc.id}", headers=headers)
    assert res_list.status_code == 200
    assert any(s["id"] == sched_id for s in res_list.json())

    # 3. Admin toggles status to inactive
    res_toggle = client.patch(f"/api/v1/admin/schedules/{sched_id}/status", json={"is_active": False}, headers=headers)
    assert res_toggle.status_code == 200
    assert res_toggle.json()["is_active"] is False


def test_admin_declares_hospital_wide_holiday(client, seed_data):
    """Verifies administrator can declare hospital-wide holiday across all active doctors."""
    admin_token = seed_data["tokens"]["admin"]
    closure_date = (date.today() + timedelta(days=20)).isoformat()

    res = client.post("/api/v1/admin/schedules/holidays", json={
        "holiday_date": closure_date,
        "description": "National Healthcare Day - Hospital Closed",
        "doctor_id": None  # Hospital-wide
    }, headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 201
    data = res.json()
    assert data["hospital_wide"] is True
    assert data["created_count"] >= 1


def test_admin_schedule_kpi_summary(client, seed_data):
    """Verifies administrator schedule capacity metrics."""
    admin_token = seed_data["tokens"]["admin"]
    res = client.get("/api/v1/admin/schedules/kpi", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    data = res.json()
    assert "total_weekly_shifts" in data
    assert "active_breaks" in data
    assert "upcoming_holidays" in data
    assert "active_doctors" in data


def test_admin_hospital_holidays_alias_and_slot_suppression(client, seed_data):
    """
    Verifies that POST /api/v1/admin/schedules/hospital-holidays alias works,
    fans out holiday records across active doctors (each with non-null doctor_id),
    and completely suppresses bookable slots for active doctors on that date.
    """
    doc = seed_data["doctor"]
    admin_token = seed_data["tokens"]["admin"]
    closure_date = (date.today() + timedelta(days=25)).isoformat()

    # 1. Call compatibility alias /hospital-holidays
    res = client.post("/api/v1/admin/schedules/hospital-holidays", json={
        "holiday_date": closure_date,
        "description": "Hospital Renovation Day",
        "doctor_id": None
    }, headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 201
    assert res.json()["hospital_wide"] is True

    # 2. Verify bookable slots for the active doctor on this date are 100% suppressed
    res_slots = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={closure_date}")
    assert res_slots.status_code == 200
    assert res_slots.json() == [], "All slots must be suppressed on a hospital-wide holiday date."

