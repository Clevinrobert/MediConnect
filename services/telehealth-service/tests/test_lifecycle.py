"""
Tests for Telehealth Session Lifecycle (Join, Leave, End, Cancel).
"""

from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.services.session_service import SessionService


def test_session_lifecycle(client: TestClient, doctor_headers, patient_headers, db_session: Session):
    mock_appt = {
        "id": 201,
        "patient_id": 1,
        "doctor_id": 2,
        "status": "SCHEDULED",
    }

    with patch.object(SessionService.appointment_client, "get_appointment", new=AsyncMock(return_value=mock_appt)):
        resp = client.post("/api/v1/sessions", headers=doctor_headers, json={"appointment_id": 201})
        session_uuid = resp.json()["session_uuid"]

    # 1. Patient joins session
    join_resp = client.post(f"/api/v1/sessions/{session_uuid}/join", headers=patient_headers)
    assert join_resp.status_code == 200
    join_data = join_resp.json()
    assert "participant_token" in join_data
    assert "meeting_url" in join_data
    assert join_data["participant_role"] == "PATIENT"

    # Verify session transitioned to IN_PROGRESS
    session_data = client.get(f"/api/v1/sessions/{session_uuid}", headers=patient_headers).json()
    assert session_data["status"] == "IN_PROGRESS"

    # 2. Patient leaves session
    leave_resp = client.post(f"/api/v1/sessions/{session_uuid}/leave", headers=patient_headers)
    assert leave_resp.status_code == 204

    # 3. Doctor ends session
    end_resp = client.post(f"/api/v1/sessions/{session_uuid}/end", headers=doctor_headers)
    assert end_resp.status_code == 200
    assert end_resp.json()["status"] == "COMPLETED"

    # 4. Cannot join completed session
    rejoin_resp = client.post(f"/api/v1/sessions/{session_uuid}/join", headers=patient_headers)
    assert rejoin_resp.status_code == 400


def test_cancel_session(client: TestClient, doctor_headers, patient_headers):
    mock_appt = {
        "id": 202,
        "patient_id": 1,
        "doctor_id": 2,
        "status": "SCHEDULED",
    }

    with patch.object(SessionService.appointment_client, "get_appointment", new=AsyncMock(return_value=mock_appt)):
        resp = client.post("/api/v1/sessions", headers=doctor_headers, json={"appointment_id": 202})
        session_uuid = resp.json()["session_uuid"]

    # Cancel session
    cancel_resp = client.post(
        f"/api/v1/sessions/{session_uuid}/cancel",
        headers=patient_headers,
        json={"reason": "Schedule conflict"},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    # Cannot join cancelled session
    join_resp = client.post(f"/api/v1/sessions/{session_uuid}/join", headers=patient_headers)
    assert join_resp.status_code == 400

