"""
Tests for Prescriptions Service and API Endpoints.
Covers electronic prescription lifecycle (draft -> issued -> cancelled),
medication items validation, issuance immutability, mandatory cancellation reason,
and RBAC retrieval rules.
"""

from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.prescription import PrescriptionStatusEnum


@pytest.fixture
def active_consultation_id(client: TestClient, seed_data, doctor_headers) -> int:
    """Helper to start an active consultation for prescription tests."""
    with patch("app.services.appointment_client.appointment_client.sync_clinical_status", return_value=True):
        res = client.post("/api/v1/consultations/start", json={"appointment_id": 101}, headers=doctor_headers)
        return res.json()["id"]


def test_create_prescription_draft_success(client: TestClient, active_consultation_id: int, doctor_headers):
    """Doctor can create a draft prescription with valid medication line items."""
    payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "Prescribed for acute migraine episodes",
        "items": [
            {
                "medication_name": "Sumatriptan Succinate",
                "strength": "50mg",
                "dosage": "1 tablet",
                "route": "Oral",
                "frequency": "Once at onset of migraine; repeat in 2 hrs if needed",
                "duration": "5 days",
                "quantity": "6 tablets",
                "instructions": "Take with full glass of water. Do not exceed 200mg in 24 hours.",
            },
            {
                "medication_name": "Ondansetron",
                "strength": "4mg",
                "dosage": "1 tablet",
                "route": "Oral",
                "frequency": "Every 8 hours as needed for nausea",
                "duration": "3 days",
                "quantity": "9 tablets",
                "instructions": "Dissolve on tongue.",
            },
        ],
    }
    res = client.post("/api/v1/prescriptions", json=payload, headers=doctor_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == PrescriptionStatusEnum.DRAFT.value
    assert data["consultation_id"] == active_consultation_id
    assert data["prescription_number"].startswith("RX-")
    assert len(data["items"]) == 2
    assert data["items"][0]["medication_name"] == "Sumatriptan Succinate"


def test_create_prescription_empty_items_rejected(client: TestClient, active_consultation_id: int, doctor_headers):
    """Creating a prescription with zero medication items is rejected."""
    payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "No items provided",
        "items": [],
    }
    res = client.post("/api/v1/prescriptions", json=payload, headers=doctor_headers)
    assert res.status_code in (400, 422)


def test_create_prescription_forbidden_for_other_doctor(client: TestClient, active_consultation_id: int, other_doctor_headers):
    """Doctor not assigned to the consultation cannot create prescriptions for it."""
    payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "Unauthorized prescription",
        "items": [
            {
                "medication_name": "Ibuprofen",
                "strength": "400mg",
                "dosage": "1 tablet",
                "route": "Oral",
                "frequency": "TID",
                "duration": "3 days",
                "quantity": "9 tablets",
                "instructions": "With food",
            }
        ],
    }
    res = client.post("/api/v1/prescriptions", json=payload, headers=other_doctor_headers)
    assert res.status_code == 403


def test_update_prescription_draft_success(client: TestClient, active_consultation_id: int, doctor_headers):
    """Doctor can update clinical notes and replace line items of a draft prescription."""
    # Create draft
    create_payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "Initial draft notes",
        "items": [
            {
                "medication_name": "Paracetamol",
                "strength": "500mg",
                "dosage": "1 tablet",
                "route": "Oral",
                "frequency": "QID",
                "duration": "3 days",
                "quantity": "12 tablets",
                "instructions": "After meals",
            }
        ],
    }
    rx = client.post("/api/v1/prescriptions", json=create_payload, headers=doctor_headers).json()
    rx_id = rx["id"]

    # Update draft
    update_payload = {
        "clinical_notes": "Updated dosage instructions following discussion",
        "items": [
            {
                "medication_name": "Paracetamol",
                "strength": "1000mg",
                "dosage": "2 tablets",
                "route": "Oral",
                "frequency": "TID",
                "duration": "3 days",
                "quantity": "18 tablets",
                "instructions": "Do not exceed 4000mg in 24 hours",
            }
        ],
    }
    res = client.put(f"/api/v1/prescriptions/{rx_id}/draft", json=update_payload, headers=doctor_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["clinical_notes"] == "Updated dosage instructions following discussion"
    assert len(data["items"]) == 1
    assert data["items"][0]["strength"] == "1000mg"


def test_issue_prescription_lifecycle_and_immutability(client: TestClient, active_consultation_id: int, doctor_headers):
    """Issuing a prescription transitions it to ISSUED and locks it against modifications."""
    # Create draft
    create_payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "Definitive discharge prescription",
        "items": [
            {
                "medication_name": "Amoxicillin",
                "strength": "500mg",
                "dosage": "1 capsule",
                "route": "Oral",
                "frequency": "Three times daily",
                "duration": "7 days",
                "quantity": "21 capsules",
                "instructions": "Complete full course.",
            }
        ],
    }
    rx = client.post("/api/v1/prescriptions", json=create_payload, headers=doctor_headers).json()
    rx_id = rx["id"]

    # Issue prescription
    issue_res = client.post(f"/api/v1/prescriptions/{rx_id}/issue", headers=doctor_headers)
    assert issue_res.status_code == 200
    issued_data = issue_res.json()
    assert issued_data["status"] == PrescriptionStatusEnum.ISSUED.value
    assert issued_data["issued_at"] is not None

    # Attempting to edit an ISSUED prescription must fail
    res_edit = client.put(
        f"/api/v1/prescriptions/{rx_id}/draft",
        json={"clinical_notes": "Attempted change after issuance"},
        headers=doctor_headers,
    )
    assert res_edit.status_code == 400
    assert "issued" in res_edit.json()["detail"].lower()


def test_cancel_prescription_requires_reason(client: TestClient, active_consultation_id: int, doctor_headers):
    """Cancelling a prescription requires a mandatory clinical justification."""
    create_payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "Prescription to be cancelled",
        "items": [
            {
                "medication_name": "Aspirin",
                "strength": "81mg",
                "dosage": "1 tablet",
                "route": "Oral",
                "frequency": "Daily",
                "duration": "30 days",
                "quantity": "30 tablets",
                "instructions": "Morning with breakfast",
            }
        ],
    }
    rx = client.post("/api/v1/prescriptions", json=create_payload, headers=doctor_headers).json()
    rx_id = rx["id"]

    # Empty reason rejected
    res_empty = client.post(f"/api/v1/prescriptions/{rx_id}/cancel", json={"reason": ""}, headers=doctor_headers)
    assert res_empty.status_code in (400, 422)

    # Valid cancellation
    cancel_payload = {"reason": "Patient disclosed bleeding ulcer history; contraindicated."}
    res_cancel = client.post(f"/api/v1/prescriptions/{rx_id}/cancel", json=cancel_payload, headers=doctor_headers)
    assert res_cancel.status_code == 200
    data = res_cancel.json()
    assert data["status"] == PrescriptionStatusEnum.CANCELLED.value
    assert data["cancellation_reason"] == cancel_payload["reason"]
    assert data["cancelled_at"] is not None


def test_prescriptions_rbac_patient_and_doctor_views(
    client: TestClient,
    active_consultation_id: int,
    doctor_headers,
    patient_headers,
    other_patient_headers,
    receptionist_headers,
):
    """Enforces role-based views for listing and getting prescriptions."""
    create_payload = {
        "consultation_id": active_consultation_id,
        "clinical_notes": "General antibiotics",
        "items": [
            {
                "medication_name": "Azithromycin",
                "strength": "250mg",
                "dosage": "2 tablets day 1, then 1 tablet daily",
                "route": "Oral",
                "frequency": "Once daily",
                "duration": "5 days",
                "quantity": "6 tablets",
                "instructions": "With water",
            }
        ],
    }
    rx = client.post("/api/v1/prescriptions", json=create_payload, headers=doctor_headers).json()
    rx_id = rx["id"]

    # Treating doctor can view
    res_doc = client.get(f"/api/v1/prescriptions/{rx_id}", headers=doctor_headers)
    assert res_doc.status_code == 200

    # Draft prescription cannot be viewed by patient
    res_pat_draft = client.get(f"/api/v1/prescriptions/{rx_id}", headers=patient_headers)
    assert res_pat_draft.status_code == 403

    # Doctor issues the prescription
    issue_res = client.post(f"/api/v1/prescriptions/{rx_id}/issue", headers=doctor_headers)
    assert issue_res.status_code == 200

    # Owning patient can view issued prescription
    res_pat = client.get(f"/api/v1/prescriptions/{rx_id}", headers=patient_headers)
    assert res_pat.status_code == 200

    # Other patient is denied
    res_other = client.get(f"/api/v1/prescriptions/{rx_id}", headers=other_patient_headers)
    assert res_other.status_code == 403

    # Receptionist list request is strictly blocked
    res_rec = client.get("/api/v1/prescriptions", headers=receptionist_headers)
    assert res_rec.status_code == 403
