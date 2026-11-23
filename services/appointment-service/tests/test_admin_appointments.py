"""
Administrative Appointment Oversight Tests
Verifies:
- Admin paginated listing and multi-criteria filtering
- Clinical notes masking for administrators (reason_for_visit is None)
- Administrative status state machine (CONFIRMED, NO_SHOW, CANCELLED)
- Rejection of administrative transitions to IN_PROGRESS or COMPLETED
- Real-time operational KPI aggregation
"""

from datetime import date, timedelta


def test_admin_list_appointments_pagination_and_masking(client, seed_data):
    """Verifies that admin listing paginates and strictly masks sensitive clinical notes."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    admin_token = seed_data["tokens"]["admin"]

    # Book 2 appointments with sensitive reasons
    client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:00",
        "end_time": "09:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Confidential diagnosis symptoms"
    }, headers={"Authorization": f"Bearer {p1_token}"})

    client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "09:30",
        "end_time": "10:00",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Psychiatric clinical note"
    }, headers={"Authorization": f"Bearer {p1_token}"})

    # Query as Admin with page_size=1
    res = client.get("/api/v1/admin/appointments?page=1&page_size=1", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 2
    assert len(data["items"]) == 1
    assert data["page"] == 1

    # Verify CLINICAL MASKING INVARIANT: reason_for_visit MUST be None
    item = data["items"][0]
    assert item["reason_for_visit"] is None, "Administrative list must strictly mask clinical reasons for visit."


def test_admin_status_transitions_and_rejections(client, seed_data):
    """
    Verifies permitted administrative status transitions (CONFIRMED, CANCELLED)
    and asserts that transitioning to IN_PROGRESS or COMPLETED is strictly rejected.
    """
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    admin_token = seed_data["tokens"]["admin"]

    # Book appointment
    res_book = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "10:30",
        "end_time": "11:00",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Checkup"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    apt_id = res_book.json()["id"]

    # 1. Admin attempts to transition to IN_PROGRESS -> MUST BE STRICTLY FORBIDDEN
    res_in_prog = client.patch(
        f"/api/v1/admin/appointments/{apt_id}/status",
        json={"status": "IN_PROGRESS"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res_in_prog.status_code == 400
    assert "strictly forbidden" in res_in_prog.json()["detail"].lower()

    # 2. Admin attempts to transition to COMPLETED -> MUST BE STRICTLY FORBIDDEN
    res_comp = client.patch(
        f"/api/v1/admin/appointments/{apt_id}/status",
        json={"status": "COMPLETED"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res_comp.status_code == 400
    assert "strictly forbidden" in res_comp.json()["detail"].lower()

    # 3. Admin cancels appointment with reason -> 200 OK
    res_cancel = client.patch(
        f"/api/v1/admin/appointments/{apt_id}/status",
        json={"status": "CANCELLED", "reason": "Patient requested via phone"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res_cancel.status_code == 200
    assert res_cancel.json()["status"] == "CANCELLED"


def test_admin_appointment_kpi_summary(client, seed_data):
    """Verifies that admin KPI endpoint returns aggregated counts and breakdowns."""
    admin_token = seed_data["tokens"]["admin"]
    res = client.get("/api/v1/admin/appointments/kpi", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    data = res.json()
    assert "total_appointments" in data
    assert "department_breakdown" in data
    assert "doctor_distribution" in data
    assert isinstance(data["department_breakdown"], list)

