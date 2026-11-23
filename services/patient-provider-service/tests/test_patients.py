"""
Tests for Patients Endpoints in Patient & Provider Service
Verifies self-service demographics, staff access, patient data isolation,
and strict role-specific response schemas (receptionist clinical masking).
"""

import pytest
from fastapi.testclient import TestClient
from tests.conftest import generate_test_token
from src.models import PatientProfile


def test_get_my_patient_profile_creates_if_not_present(client: TestClient, patient_headers):
    """Patient requesting /me for the first time auto-provisions or retrieves their baseline profile."""
    response = client.get("/api/v1/patients/me", headers=patient_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == 202
    assert "blood_group" in data
    assert "medical_history_summary" in data


def test_patient_can_access_own_full_profile(client: TestClient, patient_headers):
    """Patient updates and retrieves their own full medical profile including clinical summary."""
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


def test_patient_cannot_access_other_patient_profile(client: TestClient, patient_headers, db_session):
    """Security verification: Patient 202 cannot view Patient 203's medical profile (403 Forbidden)."""
    other_patient = PatientProfile(
        user_id=203,
        date_of_birth=None,
        gender="FEMALE",
        blood_group="A_POS",
        emergency_contact_name="Bob Smith",
        emergency_contact_phone="+1-555-0203",
        address="456 Other Ave",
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


def test_receptionist_can_access_permitted_administrative_demographics(client: TestClient, receptionist_headers, db_session):
    """Receptionist can access patient contact and administrative demographics for desk triage."""
    patient = PatientProfile(
        user_id=205,
        date_of_birth=None,
        gender="FEMALE",
        blood_group="AB_POS",
        emergency_contact_name="Alice Brown",
        emergency_contact_phone="+1-555-0205",
        address="789 Front Desk Way",
        medical_history_summary="Chronic asthma and diabetes type 2"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    # Access by patient ID
    resp = client.get(f"/api/v1/patients/{patient.id}", headers=receptionist_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == patient.id
    assert data["user_id"] == 205
    assert data["gender"] == "FEMALE"
    assert data["blood_group"] == "AB_POS"
    assert data["emergency_contact_name"] == "Alice Brown"
    assert data["emergency_contact_phone"] == "+1-555-0205"
    assert data["address"] == "789 Front Desk Way"

    # Access by user ID
    resp_user = client.get(f"/api/v1/patients/user/{patient.user_id}", headers=receptionist_headers)
    assert resp_user.status_code == 200
    assert resp_user.json()["emergency_contact_name"] == "Alice Brown"


def test_receptionist_cannot_receive_medical_history_summary(client: TestClient, receptionist_headers, db_session):
    """
    CRITICAL SECURITY CHECK:
    Receptionist accessing patient detail MUST NOT receive medical_history_summary.
    Field must be completely excluded from the serialized JSON payload.
    """
    patient = PatientProfile(
        user_id=206,
        date_of_birth=None,
        gender="MALE",
        blood_group="O_NEG",
        emergency_contact_name="Charlie Davis",
        emergency_contact_phone="+1-555-0206",
        address="101 Safe Lane",
        medical_history_summary="TOP SECRET: Severe psychiatric trauma and epilepsy"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    # Endpoint 1: GET /patients/{id}
    resp_id = client.get(f"/api/v1/patients/{patient.id}", headers=receptionist_headers)
    assert resp_id.status_code == 200
    id_data = resp_id.json()
    assert "medical_history_summary" not in id_data, "medical_history_summary must NOT be present in receptionist response"

    # Endpoint 2: GET /patients/user/{user_id}
    resp_uid = client.get(f"/api/v1/patients/user/{patient.user_id}", headers=receptionist_headers)
    assert resp_uid.status_code == 200
    uid_data = resp_uid.json()
    assert "medical_history_summary" not in uid_data, "medical_history_summary must NOT be present in receptionist response"


def test_receptionist_cannot_bypass_restrictions_through_any_endpoint(client: TestClient, receptionist_headers, db_session):
    """
    Verifies that receptionist cannot receive or write medical summaries across list or create endpoints:
    1. GET /patients list response excludes medical_history_summary
    2. POST /patients strips medical_history_summary if submitted by receptionist
    """
    # Create patient with clinical history
    patient = PatientProfile(
        user_id=207,
        date_of_birth=None,
        gender="FEMALE",
        blood_group="B_POS",
        emergency_contact_name="Eva Green",
        emergency_contact_phone="+1-555-0207",
        address="202 Park Blvd",
        medical_history_summary="Confidential oncology treatment history"
    )
    db_session.add(patient)
    db_session.commit()

    # 1. Check list endpoint:
    list_resp = client.get("/api/v1/patients", headers=receptionist_headers)
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) >= 1
    for item in items:
        assert "medical_history_summary" not in item, "List endpoint leaked medical_history_summary"

    # 2. Check create endpoint: receptionist tries to set medical_history_summary for user 208
    create_payload = {
        "user_id": 208,
        "date_of_birth": "1995-08-20",
        "gender": "MALE",
        "blood_group": "A_POS",
        "emergency_contact_name": "Frank Miller",
        "emergency_contact_phone": "+1-555-0208",
        "address": "303 Elm St",
        "medical_history_summary": "Attempted clinical injection by receptionist"
    }
    create_resp = client.post("/api/v1/patients", json=create_payload, headers=receptionist_headers)
    assert create_resp.status_code == 201
    created_data = create_resp.json()
    # Response must not contain medical_history_summary
    assert "medical_history_summary" not in created_data

    # Verify directly in DB that clinical history was not saved
    saved_profile = db_session.query(PatientProfile).filter(PatientProfile.user_id == 208).first()
    assert saved_profile is not None
    assert saved_profile.medical_history_summary == "", "Receptionist was able to write medical_history_summary"


def test_doctor_access_follows_verified_authorization_rules(client: TestClient, doctor_headers, db_session):
    """
    Doctors can access patient profile with full clinical medical_history_summary
    in accordance with verified authoritative monolith rules.
    """
    patient = PatientProfile(
        user_id=209,
        date_of_birth=None,
        gender="MALE",
        blood_group="O_POS",
        emergency_contact_name="Grace Hopper",
        emergency_contact_phone="+1-555-0209",
        address="404 Tech Way",
        medical_history_summary="Cardiovascular hypertension; penicillin allergy"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    resp = client.get(f"/api/v1/patients/{patient.id}", headers=doctor_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == patient.id
    assert data["medical_history_summary"] == "Cardiovascular hypertension; penicillin allergy"


def test_admin_permissions_remain_intact(client: TestClient, admin_headers, db_session):
    """Admins retain administrative supervision and can view full profile."""
    patient = PatientProfile(
        user_id=210,
        date_of_birth=None,
        gender="FEMALE",
        blood_group="AB_NEG",
        emergency_contact_name="Hank Hill",
        emergency_contact_phone="+1-555-0210",
        address="505 Arlen St",
        medical_history_summary="Audited institutional baseline"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    resp = client.get(f"/api/v1/patients/{patient.id}", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == patient.id
    assert data["medical_history_summary"] == "Audited institutional baseline"


def test_unauthorized_patient_access_without_role(client: TestClient, db_session):
    """A user with an unauthorized role (e.g. GUEST or empty) cannot view patient profiles."""
    patient = PatientProfile(
        user_id=211,
        date_of_birth=None,
        gender="MALE",
        blood_group="B_NEG",
        medical_history_summary="Confidential"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    guest_token = generate_test_token(user_id=999, username="guest_user", roles=["GUEST"])
    headers = {"Authorization": f"Bearer {guest_token}"}

    resp = client.get(f"/api/v1/patients/{patient.id}", headers=headers)
    assert resp.status_code == 403
    assert "access denied" in resp.json()["detail"].lower()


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


def test_dual_role_receptionist_and_doctor_access(client: TestClient, db_session):
    """
    Verifies role combination behavior:
    1. A user holding both RECEPTIONIST and DOCTOR roles is authorized for clinical care and receives the full profile.
    2. A user holding only RECEPTIONIST role receives the administrative profile without medical_history_summary.
    """
    patient = PatientProfile(
        user_id=212,
        date_of_birth=None,
        gender="MALE",
        blood_group="O_POS",
        emergency_contact_name="Ian Malcolm",
        emergency_contact_phone="+1-555-0212",
        address="Jurassic Blvd",
        medical_history_summary="Severe allergy to antibiotics"
    )
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)

    # Dual role: RECEPTIONIST + DOCTOR
    dual_token = generate_test_token(user_id=401, username="dr_frontdesk", roles=["RECEPTIONIST", "DOCTOR"])
    dual_headers = {"Authorization": f"Bearer {dual_token}"}
    resp_dual = client.get(f"/api/v1/patients/{patient.id}", headers=dual_headers)
    assert resp_dual.status_code == 200
    assert "medical_history_summary" in resp_dual.json()
    assert resp_dual.json()["medical_history_summary"] == "Severe allergy to antibiotics"

    # Receptionist only
    rec_token = generate_test_token(user_id=402, username="pure_receptionist", roles=["RECEPTIONIST"])
    rec_headers = {"Authorization": f"Bearer {rec_token}"}
    resp_rec = client.get(f"/api/v1/patients/{patient.id}", headers=rec_headers)
    assert resp_rec.status_code == 200
    assert "medical_history_summary" not in resp_rec.json()


