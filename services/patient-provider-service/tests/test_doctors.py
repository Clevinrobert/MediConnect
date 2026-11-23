"""
Tests for Doctor Endpoints in Patient & Provider Service
Verifies public doctor search, credentials directory, doctor self-management, and admin provisioning.
"""

import pytest
from fastapi.testclient import TestClient


def test_doctor_search_public(client: TestClient, admin_headers, sample_department):
    """Public doctor directory search with department and telehealth filters."""
    # First provision a doctor as Admin
    payload = {
        "user_id": 101,
        "license_number": "MED-10101-TX",
        "department_id": sample_department.id,
        "consultation_fee": 150.00,
        "bio": "Expert cardiologist with 15 years clinical experience.",
        "qualifications": "MD, FACC",
        "years_of_experience": 15,
        "is_available_for_telehealth": True,
        "is_active": True
    }
    create_resp = client.post("/api/v1/doctors", json=payload, headers=admin_headers)
    assert create_resp.status_code == 201

    # Search doctors publicly
    resp = client.get(f"/api/v1/doctors?department_id={sample_department.id}")
    assert resp.status_code == 200
    docs = resp.json()
    assert len(docs) >= 1
    assert any(d["license_number"] == "MED-10101-TX" for d in docs)

    # Search with telehealth filter
    resp_tele = client.get("/api/v1/doctors?telehealth_only=true")
    assert resp_tele.status_code == 200
    assert any(d["license_number"] == "MED-10101-TX" for d in resp_tele.json())


def test_doctor_self_profile_and_update(client: TestClient, doctor_headers, admin_headers, sample_department):
    """Doctor retrieves and updates their own professional bio and consultation fee."""
    # Provision doctor 101 if not already present
    payload = {
        "user_id": 101,
        "license_number": "DOC-101-SELF",
        "department_id": sample_department.id,
        "consultation_fee": 120.00,
        "bio": "Initial bio",
        "qualifications": "MD",
        "years_of_experience": 8,
        "is_available_for_telehealth": False
    }
    client.post("/api/v1/doctors", json=payload, headers=admin_headers)

    # Doctor views own profile
    resp_me = client.get("/api/v1/doctors/me", headers=doctor_headers)
    assert resp_me.status_code == 200
    assert resp_me.json()["user_id"] == 101

    # Doctor updates own bio and fees
    update_payload = {
        "consultation_fee": 175.50,
        "bio": "Updated bio with sub-speciality focus",
        "is_available_for_telehealth": True
    }
    resp_update = client.put("/api/v1/doctors/me", json=update_payload, headers=doctor_headers)
    assert resp_update.status_code == 200
    updated = resp_update.json()
    assert float(updated["consultation_fee"]) == 175.50
    assert updated["is_available_for_telehealth"] is True
    assert "Updated bio" in updated["bio"]


def test_admin_doctor_provisioning_and_speciality_assignment(client: TestClient, admin_headers, sample_department, sample_speciality):
    """Admin provisions doctor and assigns clinical specialities via M2M relationship."""
    # Create doctor
    payload = {
        "user_id": 105,
        "license_number": "MED-SPEC-105",
        "department_id": sample_department.id,
        "consultation_fee": 200.00,
        "bio": "Interventional specialist",
        "qualifications": "MD, PhD",
        "years_of_experience": 12,
        "speciality_ids": [sample_speciality.id],
        "primary_speciality_id": sample_speciality.id
    }
    create_resp = client.post("/api/v1/doctors", json=payload, headers=admin_headers)
    assert create_resp.status_code == 201
    doc_data = create_resp.json()
    doc_id = doc_data["id"]
    assert len(doc_data["specialities"]) == 1
    assert doc_data["specialities"][0]["speciality_id"] == sample_speciality.id
    assert doc_data["specialities"][0]["is_primary"] is True

    # Re-assign / modify specialities
    assign_payload = {
        "speciality_ids": [sample_speciality.id],
        "primary_speciality_id": None
    }
    assign_resp = client.post(f"/api/v1/doctors/{doc_id}/specialities", json=assign_payload, headers=admin_headers)
    assert assign_resp.status_code == 200
    assert assign_resp.json()["specialities"][0]["speciality_id"] == sample_speciality.id
    assert assign_resp.json()["specialities"][0]["is_primary"] is False


def test_doctor_creation_forbidden_for_non_admin(client: TestClient, doctor_headers, patient_headers):
    """Only Admins can provision doctor records; doctors and patients are blocked (403)."""
    payload = {
        "user_id": 999,
        "license_number": "MED-FORBIDDEN",
        "consultation_fee": 100.00
    }
    assert client.post("/api/v1/doctors", json=payload, headers=doctor_headers).status_code == 403
    assert client.post("/api/v1/doctors", json=payload, headers=patient_headers).status_code == 403
