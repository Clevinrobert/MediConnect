"""
Appointment Cancellation & Immediate Slot Release Tests
Verifies:
- Cancellation sets status to CANCELLED and records mandatory reason
- Slot is immediately released and becomes available in slot engine
- Cancelling already cancelled appointment is rejected
"""

def test_cancellation_releases_slot_immediately(client, seed_data):
    """Verifies that appointment cancellation immediately releases the slot for other patients."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    p2_token = seed_data["tokens"]["patient2"]

    # 1. Patient 1 books 15:00 - 15:30
    res_book = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "15:00",
        "end_time": "15:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Temporary booking"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res_book.status_code == 201
    apt_id = res_book.json()["id"]

    # 2. Verify slot is occupied
    res_slots1 = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={t_date.isoformat()}")
    assert "15:00" not in [s["start_time"] for s in res_slots1.json()]

    # 3. Patient 1 cancels appointment
    res_cancel = client.post(f"/api/v1/appointments/{apt_id}/cancel", json={
        "reason": "Change of plans"
    }, headers={"Authorization": f"Bearer {p1_token}"})
    assert res_cancel.status_code == 200
    data = res_cancel.json()
    assert data["status"] == "CANCELLED"
    assert data["cancellation_reason"] == "Change of plans"

    # 4. Verify slot is immediately available in slot engine
    res_slots2 = client.get(f"/api/v1/doctors/{doc.id}/available-slots?date={t_date.isoformat()}")
    assert "15:00" in [s["start_time"] for s in res_slots2.json()], "Cancelled slot must be immediately released."

    # 5. Patient 2 can now successfully book the released slot
    res_book2 = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "15:00",
        "end_time": "15:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Booking newly freed slot"
    }, headers={"Authorization": f"Bearer {p2_token}"})
    assert res_book2.status_code == 201


def test_cancel_already_cancelled_rejected(client, seed_data):
    """Verifies that attempting to cancel an already cancelled appointment returns 400 Bad Request."""
    doc = seed_data["doctor"]
    t_date = seed_data["tomorrow"]
    p1_token = seed_data["tokens"]["patient1"]
    headers = {"Authorization": f"Bearer {p1_token}"}

    res_book = client.post("/api/v1/appointments", json={
        "doctor_id": doc.id,
        "appointment_date": t_date.isoformat(),
        "start_time": "16:00",
        "end_time": "16:30",
        "appointment_type": "IN_PERSON",
        "reason_for_visit": "Double cancel test"
    }, headers=headers)
    apt_id = res_book.json()["id"]

    # First cancel -> 200
    res_cancel1 = client.post(f"/api/v1/appointments/{apt_id}/cancel", json={"reason": "First cancel"}, headers=headers)
    assert res_cancel1.status_code == 200

    # Second cancel -> 400
    res_cancel2 = client.post(f"/api/v1/appointments/{apt_id}/cancel", json={"reason": "Second cancel"}, headers=headers)
    assert res_cancel2.status_code == 400
    assert "already cancelled" in res_cancel2.json()["detail"].lower()

