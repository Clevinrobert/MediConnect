"""
Tests for Department Endpoints in Patient & Provider Service
"""

import pytest
from fastapi.testclient import TestClient
from src.models import Department


def test_list_departments_public(client: TestClient, sample_department):
    """Public retrieval of active departments."""
    response = client.get("/api/v1/departments")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    names = [d["name"] for d in data]
    assert "Cardiology" in names


def test_get_department_by_id(client: TestClient, sample_department):
    """Retrieves department details with specialities by ID."""
    response = client.get(f"/api/v1/departments/{sample_department.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == sample_department.id
    assert data["name"] == "Cardiology"
    assert data["code"] == "CARD"
    assert "specialities" in data


def test_get_department_not_found(client: TestClient):
    """404 returned for non-existent department."""
    response = client.get("/api/v1/departments/99999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_create_department_admin(client: TestClient, admin_headers):
    """Admin can create new clinical departments."""
    payload = {
        "name": "Neurology",
        "code": "NEUR",
        "description": "Brain and nervous system disorders",
    }
    response = client.post("/api/v1/departments", json=payload, headers=admin_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Neurology"
    assert data["code"] == "NEUR"
    assert data["is_active"] is True


def test_create_department_forbidden_for_patient(client: TestClient, patient_headers):
    """Patients cannot create departments (403 Forbidden)."""
    payload = {
        "name": "Orthopedics",
        "code": "ORTH",
        "description": "Bones and joints",
    }
    response = client.post("/api/v1/departments", json=payload, headers=patient_headers)
    assert response.status_code == 403


def test_create_department_duplicate_code_conflict(client: TestClient, admin_headers, sample_department):
    """Attempting to create department with duplicate code raises 409 Conflict."""
    payload = {
        "name": "Another Cardiology",
        "code": "CARD",  # existing code
        "description": "Duplicate",
    }
    response = client.post("/api/v1/departments", json=payload, headers=admin_headers)
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


def test_update_department_admin(client: TestClient, admin_headers, sample_department):
    """Admin updates existing department details."""
    payload = {
        "name": "Cardiology & Vascular Center",
        "description": "Comprehensive cardiac and vascular clinical services"
    }
    response = client.put(f"/api/v1/departments/{sample_department.id}", json=payload, headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Cardiology & Vascular Center"
    assert "Comprehensive cardiac" in data["description"]


def test_toggle_department_status(client: TestClient, admin_headers, sample_department):
    """Admin can activate or deactivate a department."""
    response = client.patch(
        f"/api/v1/departments/{sample_department.id}/status",
        json={"is_active": False},
        headers=admin_headers
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # Check listing with is_active filter
    resp_active = client.get("/api/v1/departments?is_active=true")
    assert resp_active.status_code == 200
    active_ids = [d["id"] for d in resp_active.json()]
    assert sample_department.id not in active_ids
