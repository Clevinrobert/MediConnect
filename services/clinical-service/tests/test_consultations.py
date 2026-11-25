"""
Tests for Consultations Service and API Endpoints.
Covers consultation encounter lifecycle, assigned doctor authorization,
idempotency, draft note auto-saves, completion locking, amendments, and patient history privacy.
"""

from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.consultation import Consultation, ConsultationStatusEnum


def test_start_consultation_success(client: TestClient, seed_data, doctor_headers):
    """Assigned doctor can start a consultation for confirmed appointment."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True) as mock_sync:
        res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        assert res.status_code == 201
        data = res.json()
        assert data["appointment_id"] == 101
        assert data["status"] == ConsultationStatusEnum.IN_PROGRESS.value
        assert data["patient_id"] == 1
        assert data["doctor_id"] == 1
        mock_sync.assert_called_once_with(
            appointment_id=101,
            status="IN_PROGRESS",
            doctor_id=1,
            consultation_id=data["id"],
        )


def test_start_consultation_idempotency(client: TestClient, seed_data, doctor_headers):
    """Calling start again for an appointment with an existing consultation returns the existing record."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        res1 = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        assert res1.status_code == 201
        c_id1 = res1.json()["id"]

        res2 = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        assert res2.status_code == 201
        c_id2 = res2.json()["id"]
        assert c_id1 == c_id2


def test_start_consultation_forbidden_for_non_doctor(client: TestClient, seed_data, patient_headers, receptionist_headers):
    """Non-doctor roles (patient, receptionist) cannot start consultations."""
    res_pat = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=patient_headers)
    assert res_pat.status_code == 403

    res_rec = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=receptionist_headers)
    assert res_rec.status_code == 403


def test_start_consultation_forbidden_for_unassigned_doctor(client: TestClient, seed_data, other_doctor_headers):
    """A doctor who is not assigned to the appointment cannot start the consultation."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=other_doctor_headers)
        assert res.status_code == 403
        assert "not the assigned doctor" in res.json()["detail"]


def test_start_consultation_cancelled_appointment_rejected(client: TestClient, seed_data, doctor_headers):
    """Attempting to start a consultation on a cancelled appointment returns 400 Bad Request."""
    res = client.post("/api/v1/consultations/start", json={"appointment_id": 102}, headers=doctor_headers)
    assert res.status_code == 400
    assert "cancelled appointment" in res.json()["detail"].lower()


def test_start_consultation_nonexistent_appointment_rejected(client: TestClient, seed_data, doctor_headers):
    """Attempting to start a consultation on a non-existent appointment returns 400 Bad Request."""
    res = client.post("/api/v1/consultations/start", json={"appointment_id": 99999}, headers=doctor_headers)
    assert res.status_code == 400
    assert "not found" in res.json()["detail"].lower()


def test_update_consultation_draft_success(client: TestClient, seed_data, doctor_headers):
    """Assigned doctor can update draft consultation clinical notes and diagnosis."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]

        update_payload = {
            "chief_complaint": "Severe migraine with aura and photophobia",
            "examination_notes": "Pupils equal and reactive. Cranial nerves intact.",
            "diagnosis": "Acute Migraine with Aura",
            "treatment_plan": "Sumatriptan 50mg PO PRN; dark quiet room rest.",
        }
        res = client.put(f"/api/v1/consultations/{c_id}/draft", json=update_payload, headers=doctor_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["chief_complaint"] == update_payload["chief_complaint"]
        assert data["examination_notes"] == update_payload["examination_notes"]
        assert data["diagnosis"] == update_payload["diagnosis"]
        assert data["treatment_plan"] == update_payload["treatment_plan"]


def test_update_consultation_draft_forbidden_for_other_doctor(client: TestClient, seed_data, doctor_headers, other_doctor_headers):
    """Unassigned doctor cannot update another doctor's consultation draft."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]

        res = client.put(
            f"/api/v1/consultations/{c_id}/draft",
            json={"chief_complaint": "Unauthorized edit"},
            headers=other_doctor_headers,
        )
        assert res.status_code == 403


def test_complete_consultation_success(client: TestClient, seed_data, doctor_headers):
    """Assigned doctor can complete consultation; transitions status and locks consultation."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True) as mock_sync:
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]

        complete_res = client.post(f"/api/v1/consultations/{c_id}/complete", headers=doctor_headers)
        assert complete_res.status_code == 200
        c_data = complete_res.json()
        assert c_data["status"] == ConsultationStatusEnum.COMPLETED.value
        assert c_data["completed_at"] is not None

        mock_sync.assert_called_with(
            appointment_id=101,
            status="COMPLETED",
            doctor_id=1,
            consultation_id=c_id,
        )


def test_update_completed_consultation_rejected(client: TestClient, seed_data, doctor_headers):
    """Draft updates on a COMPLETED consultation are rejected to preserve medical record integrity."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]
        client.post(f"/api/v1/consultations/{c_id}/complete", headers=doctor_headers)

        res = client.put(
            f"/api/v1/consultations/{c_id}/draft",
            json={"diagnosis": "Attempted modification after completion"},
            headers=doctor_headers,
        )
        assert res.status_code == 400
        assert "completed" in res.json()["detail"].lower()


def test_consultation_amendments(client: TestClient, seed_data, doctor_headers, other_doctor_headers):
    """Amendments are allowed only on completed consultations by treating doctor."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]

        # Attempting amendment on IN_PROGRESS consultation must fail
        res_early = client.post(
            f"/api/v1/consultations/{c_id}/amendments",
            json={"amendment_note": "Early addendum", "reason": "Patient called back"},
            headers=doctor_headers,
        )
        assert res_early.status_code == 400
        assert "completed" in res_early.json()["detail"].lower()

        # Complete consultation
        client.post(f"/api/v1/consultations/{c_id}/complete", headers=doctor_headers)

        # Attempt amendment by unauthorized doctor must fail
        res_unauth = client.post(
            f"/api/v1/consultations/{c_id}/amendments",
            json={"amendment_note": "Doctor 2 addendum", "reason": "Second opinion"},
            headers=other_doctor_headers,
        )
        assert res_unauth.status_code == 403

        # Legitimate amendment by treating doctor succeeds
        res_ok = client.post(
            f"/api/v1/consultations/{c_id}/amendments",
            json={
                "amendment_note": "Patient reported allergy to aspirin during follow-up call.",
                "reason": "Late patient disclosure",
            },
            headers=doctor_headers,
        )
        assert res_ok.status_code == 201
        amendment_data = res_ok.json()
        assert amendment_data["consultation_id"] == c_id
        assert "aspirin" in amendment_data["amendment_note"]

        # Verify amendment listing
        list_res = client.get(f"/api/v1/consultations/{c_id}/amendments", headers=doctor_headers)
        assert list_res.status_code == 200
        items = list_res.json()
        assert len(items) == 1
        assert items[0]["id"] == amendment_data["id"]


def test_get_consultation_object_level_authorization(client: TestClient, seed_data, doctor_headers, patient_headers, other_patient_headers):
    """Doctor and owning patient can view consultation; other patient is denied."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]

        # Doctor access
        res_doc = client.get(f"/api/v1/consultations/{c_id}", headers=doctor_headers)
        assert res_doc.status_code == 200

        # In-progress consultation is private to treating doctor; patient cannot view
        res_pat_inprogress = client.get(f"/api/v1/consultations/{c_id}", headers=patient_headers)
        assert res_pat_inprogress.status_code == 403

        # Complete consultation
        client.post(f"/api/v1/consultations/{c_id}/complete", headers=doctor_headers)

        # Owning patient access once completed (user_id=2 owns patient_id=1)
        res_pat = client.get(f"/api/v1/consultations/{c_id}", headers=patient_headers)
        assert res_pat.status_code == 200

        # Unrelated patient access (user_id=6 owns patient_id=2)
        res_other = client.get(f"/api/v1/consultations/{c_id}", headers=other_patient_headers)
        assert res_other.status_code == 403


def test_patient_clinical_history_rbac(client: TestClient, seed_data, doctor_headers, patient_headers, receptionist_headers, other_patient_headers):
    """Patient clinical history queries enforce doctor or self access; staff is blocked."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        start_res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        c_id = start_res.json()["id"]
        client.post(f"/api/v1/consultations/{c_id}/complete", headers=doctor_headers)

        # Treating doctor can view patient history
        res_doc = client.get("/api/v1/patients/1/clinical-history", headers=doctor_headers)
        assert res_doc.status_code == 200
        data_doc = res_doc.json()
        assert data_doc["patient_id"] == 1
        assert len(data_doc["consultations"]) >= 1

        # Patient viewing their own history
        res_pat = client.get("/api/v1/patients/1/clinical-history", headers=patient_headers)
        assert res_pat.status_code == 200

        # Other patient viewing another patient's history is blocked
        res_other = client.get("/api/v1/patients/1/clinical-history", headers=other_patient_headers)
        assert res_other.status_code == 403

        # Receptionist is strictly blocked
        res_rec = client.get("/api/v1/patients/1/clinical-history", headers=receptionist_headers)
        assert res_rec.status_code == 403
