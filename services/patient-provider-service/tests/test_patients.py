"""
Tests for Patients Endpoints in Patient & Provider Service
Verifies self-service demographics, staff access, and patient data isolation.
"""

import pytest
from fastapi.testclient import TestClient


def test_get_my_patient_profile_creates_if_not_present(client: TestClient, patient_headers):
    """Patient requesting /me for the first time auto-provisions or retrieves their baseline profile."""
    response = client.get("/api/v1/patients/me", headers=patient_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == 202
    assert "blood_group" in data


def test_update_my_patient_profile(client: TestClient, patient_headers):
    """Patient updates their own demographics and emergency contact information."""
    # Ensure profile exists
    client.get("/api/v1/patients/me", headers=patient_headers)

    payload = {
        "date_of_birth": "1990-05-15",
        "gender": "MALE",
        "blood_group": "O_POS",
        "medical_history_summary": "Allergies: Penicillin, Peanuts",
        "emergency_contact_name": "Jane Doe",
        "emergency_contact_phone": "+1-555-0199",
        "address": "123 Main St"
    }
    response = client.put("/api/v1/patients/me", json=payload, headers=patient_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == 202
    assert data["blood_group"] == "O_POS"
    assert data["medical_history_summary"] == "Allergies: Penicillin, Peanuts"
    assert data["emergency_contact_name"] == "Jane Doe"


def test_patient_isolation_cannot_view_other_patient_profile(client: TestClient, patient_headers, db_session):
    """Security verification: Patient 202 cannot view Patient 203's medical profile (403 Forbidden)."""
    # Create profile for user 203 directly
    from src.models import PatientProfile
    other_patient = PatientProfile(
        user_id=203,
        date_of_birth=None,
        gender="FEMALE",
        blood_group="A_POS",
        medical_history_summary="Confidential notes"
    )
    db_session.add(other_patient)
    db_session.commit()
    db_session.refresh(other_patient)

    # Patient 202 tries to view Patient 203's profile by ID
    response = client.get(f"/api/v1/patients/{other_patient.id}", headers=patient_headers)
    assert response.status_code == 403
    assert "only view your own" in response.json()["detail"].lower()

    # Patient 202 tries to view Patient 203's profile by user_id
    resp_user = client.get(f"/api/v1/patients/user/{other_patient.user_id}", headers=patient_headers)
    assert resp_user.status_code == 403
    assert "only view your own" in resp_user.json()["detail"].lower()


def test_staff_can_view_patient_profile(client: TestClient, doctor_headers, admin_headers, db_session):
    """Doctors and Admins can access patient medical demographics for care delivery."""
    from src.models import PatientProfile
    patient = PatientProfile(
        user_id=204,
        date_of_birth=None,
        gender="MALE",
        blood_group="B_POS",
        medical_history_summary="Asthma"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    # Doctor views patient
    resp_doc = client.get(f"/api/v1/patients/{patient.id}", headers=doctor_headers)
    assert resp_doc.status_code == 200
    assert resp_doc.json()["user_id"] == 204

    # Admin views patient
    resp_adm = client.get(f"/api/v1/patients/{patient.id}", headers=admin_headers)
    assert resp_adm.status_code == 200
    assert resp_adm.json()["user_id"] == 204


def test_list_patients_staff_allowed_patient_forbidden(client: TestClient, patient_headers, receptionist_headers, doctor_headers):
    """Only staff (Doctor, Receptionist, Admin) can list patient directory; patients are forbidden (403)."""
    # Patient forbidden
    resp_patient = client.get("/api/v1/patients", headers=patient_headers)
    assert resp_patient.status_code == 403

    # Receptionist allowed
    resp_rec = client.get("/api/v1/patients", headers=receptionist_headers)
    assert resp_rec.status_code == 200
    assert "items" in resp_rec.json()
    assert "total" in resp_rec.json()

    # Doctor allowed
    resp_doc = client.get("/api/v1/patients", headers=doctor_headers)
    assert resp_doc.status_code == 200
