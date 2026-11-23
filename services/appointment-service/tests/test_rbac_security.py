"""
RBAC & Negative Authorization Tests
Verifies:
- Unauthenticated requests return 401 Unauthorized
- Patient cannot view other patient's appointment (403)
- Patient cannot manage doctor schedules (403)
- Patient cannot access admin oversight endpoints (403)
- Doctor cannot book appointments directly (403)
"""

def test_unauthenticated_request_rejected(client):
    """Verifies that requests without bearer token return 401 Unauthorized."""
    res = client.get("/api/v1/appointments")
    assert res.status_code == 401


def test_patient_cannot_view_other_patient_appointment(client, seed_data):
    """Verifies that Patient A cannot view Patient B's appointment details (403 Forbidden)."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # Patient 1 books appointment
    res_book = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "12:00",
        "end_time": "12:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Private medical concern"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    apt_id = res_book.json()["id"]

    # Patient 2 attempts to read Patient 1's appointment
    res_access = client.get(f"/api/v1/appointments/{apt_id}", headers={"Authorization": f"Bearer {p2_token}"})
    assert res_access.status_code == 403


def test_patient_cannot_access_doctor_or_admin_endpoints(client, seed_data):
    """Verifies that patient token cannot access doctor self-service or admin oversight."""
    p1_token = seed_data["tokens"]["patient1"]
    headers = {"Authorization": f"Bearer {p1_token}"}

    # Cannot manage doctor schedules
    res1 = client.get("/api/v1/doctors/me/schedules", headers=headers)
    assert res1.status_code == 403

    # Cannot access admin appointments
    res2 = client.get("/api/v1/admin/appointments", headers=headers)
    assert res2.status_code == 403

    # Cannot access admin KPI
    res3 = client.get("/api/v1/admin/schedules/kpi", headers=headers)
    assert res3.status_code == 403


def test_doctor_cannot_book_appointments(client, seed_data):
    """Verifies that DOCTOR role cannot directly book patient appointments."""
    doc = seed_data["doctor"]
    doc_token = seed_data["tokens"]["doctor"]
    t_date = seed_data["tomorrow"]

    payload = {
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "14:00",
        "end_time": "14:30",
        "appointment_type": "IN_PERSON"
    }
    res = client.post("/api/v1/appointments", json=payload, headers={"Authorization": f"Bearer {doc_token}"})
    assert res.status_code == 403

