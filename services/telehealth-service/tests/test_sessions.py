"""
Tests for Telehealth Session Creation, Idempotency, and Participant Isolation.
"""

from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.services.session_service import SessionService


def test_create_session_and_idempotency(client: TestClient, doctor_headers, db_session: Session):
    # Mock Appointment Service response
    mock_appt = {
        "id": 101,
        "patient_id": 1,
        "doctor_id": 2,
        "status": "SCHEDULED",
        "appointment_date": "2026-12-01",
        "start_time": "10:00:00",
        "end_time": "10:45:00",
    }

    with patch.object(SessionService.appointment_client, "get_appointment", new=AsyncMock(return_value=mock_appt)):
        # 1. First creation
        resp1 = client.post("/api/v1/sessions", headers=doctor_headers, json={"appointment_id": 101})
        assert resp1.status_code == 201
        data1 = resp1.json()
        assert data1["appointment_id"] == 101
        assert data1["patient_id"] == 1
        assert data1["doctor_id"] == 2
        assert data1["status"] == "SCHEDULED"
        session_uuid = data1["session_uuid"]

        # 2. Second creation for same appointment -> Idempotent response
        resp2 = client.post("/api/v1/sessions", headers=doctor_headers, json={"appointment_id": 101})
        assert resp2.status_code == 201
        data2 = resp2.json()
        assert data2["session_uuid"] == session_uuid
        assert data2["id"] == data1["id"]


def test_participant_isolation(client: TestClient, doctor_headers, patient_headers, other_patient_headers, db_session: Session):
    mock_appt = {
        "id": 102,
        "patient_id": 1,
        "doctor_id": 2,
        "status": "SCHEDULED",
    }

    with patch.object(SessionService.appointment_client, "get_appointment", new=AsyncMock(return_value=mock_appt)):
        resp = client.post("/api/v1/sessions", headers=doctor_headers, json={"appointment_id": 102})
        session_uuid = resp.json()["session_uuid"]

    # Patient 1 (assigned) can view session
    get_resp = client.get(f"/api/v1/sessions/{session_uuid}", headers=patient_headers)
    assert get_resp.status_code == 200

    # Patient 3 (unassigned) CANNOT view session -> 403 Forbidden
    get_forbidden = client.get(f"/api/v1/sessions/{session_uuid}", headers=other_patient_headers)
    assert get_forbidden.status_code == 403


def test_cannot_create_session_for_cancelled_appointment(client: TestClient, doctor_headers):
    mock_appt = {
        "id": 103,
        "patient_id": 1,
        "doctor_id": 2,
        "status": "CANCELLED",
    }

    with patch.object(SessionService.appointment_client, "get_appointment", new=AsyncMock(return_value=mock_appt)):
        resp = client.post("/api/v1/sessions", headers=doctor_headers, json={"appointment_id": 103})
        assert resp.status_code == 400
        assert "cancelled" in resp.text.lower()

