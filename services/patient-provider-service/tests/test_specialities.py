"""
Tests for Specialities Endpoints in Patient & Provider Service
"""

import pytest
from fastapi.testclient import TestClient


def test_list_specialities_public(client: TestClient, sample_speciality):
    """Public listing of clinical specialities."""
    response = client.get("/api/v1/specialities")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    codes = [s["code"] for s in data]
    assert "INT-CARD" in codes


def test_list_specialities_filter_by_department(client: TestClient, sample_speciality, sample_department):
    """Filter specialities by department_id."""
    response = client.get(f"/api/v1/specialities?department_id={sample_department.id}")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert all(s["department_id"] == sample_department.id for s in data)


def test_get_speciality_by_id(client: TestClient, sample_speciality):
    """Retrieves speciality details by ID."""
    response = client.get(f"/api/v1/specialities/{sample_speciality.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == sample_speciality.id
    assert data["name"] == "Interventional Cardiology"
    assert data["code"] == "INT-CARD"


def test_get_speciality_not_found(client: TestClient):
    """404 returned for missing speciality."""
    response = client.get("/api/v1/specialities/99999")
    assert response.status_code == 404


def test_create_speciality_admin(client: TestClient, admin_headers, sample_department):
    """Admin can create a new speciality under a valid department."""
    payload = {
        "name": "Electrophysiology",
        "code": "EP-CARD",
        "department_id": sample_department.id,
        "description": "Heart rhythm management and ablation"
    }
    response = client.post("/api/v1/specialities", json=payload, headers=admin_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Electrophysiology"
    assert data["code"] == "EP-CARD"
    assert data["department_id"] == sample_department.id


def test_create_speciality_invalid_department(client: TestClient, admin_headers):
    """Creation fails with 400 Bad Request when department_id does not exist."""
    payload = {
        "name": "Pediatric Surgery",
        "code": "PED-SURG",
        "department_id": 99999,
        "description": "Invalid department test"
    }
    response = client.post("/api/v1/specialities", json=payload, headers=admin_headers)
    assert response.status_code == 400
    assert "not found" in response.json()["detail"].lower()


def test_create_speciality_forbidden_for_doctor(client: TestClient, doctor_headers, sample_department):
    """Doctors cannot create specialities (403 Forbidden)."""
    payload = {
        "name": "Nuclear Cardiology",
        "code": "NUC-CARD",
        "department_id": sample_department.id
    }
    response = client.post("/api/v1/specialities", json=payload, headers=doctor_headers)
    assert response.status_code == 403


def test_update_speciality_admin(client: TestClient, admin_headers, sample_speciality):
    """Admin updates speciality name and description."""
    payload = {
        "name": "Advanced Interventional Cardiology",
        "description": "Percutaneous coronary and structural interventions"
    }
    response = client.put(f"/api/v1/specialities/{sample_speciality.id}", json=payload, headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Advanced Interventional Cardiology"
    assert "structural" in data["description"]
