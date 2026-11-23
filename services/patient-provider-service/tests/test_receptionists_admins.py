"""
Tests for Receptionist and Administrator Endpoints in Patient & Provider Service
"""

import pytest
from fastapi.testclient import TestClient


def test_create_and_get_receptionist_profile(client: TestClient, admin_headers, receptionist_headers):
    """Admin provisions receptionist profile, receptionist reads their profile via /me."""
    payload = {
        "user_id": 303,
        "staff_id": "REC-303-EAST",
        "desk_location": "Main Lobby Reception Desk A",
        "shift_details": "Morning Shift: 07:00 - 15:30"
    }
    create_resp = client.post("/api/v1/receptionists", json=payload, headers=admin_headers)
    assert create_resp.status_code == 201
    data = create_resp.json()
    assert data["user_id"] == 303
    assert data["staff_id"] == "REC-303-EAST"
    rec_id = data["id"]

    # Receptionist reads own profile
    resp_me = client.get("/api/v1/receptionists/me", headers=receptionist_headers)
    assert resp_me.status_code == 200
    assert resp_me.json()["user_id"] == 303

    # Admin reads profile by ID
    resp_id = client.get(f"/api/v1/receptionists/{rec_id}", headers=admin_headers)
    assert resp_id.status_code == 200
    assert resp_id.json()["staff_id"] == "REC-303-EAST"


def test_receptionist_creation_forbidden_for_non_admin(client: TestClient, patient_headers, receptionist_headers):
    """Non-admins cannot provision receptionist profiles (403 Forbidden)."""
    payload = {
        "user_id": 304,
        "staff_id": "REC-304",
        "desk_location": "Wing B"
    }
    assert client.post("/api/v1/receptionists", json=payload, headers=patient_headers).status_code == 403
    assert client.post("/api/v1/receptionists", json=payload, headers=receptionist_headers).status_code == 403


def test_create_and_get_admin_profile(client: TestClient, admin_headers):
    """Admin creates governance profile, reads own profile via /me and by ID."""
    payload = {
        "user_id": 1,
        "employee_id": "ADM-001-SUP",
        "department_access": "GLOBAL",
        "office_location": "Building A, Suite 400",
        "is_master_admin": True
    }
    create_resp = client.post("/api/v1/admins", json=payload, headers=admin_headers)
    assert create_resp.status_code == 201
    data = create_resp.json()
    assert data["user_id"] == 1
    assert data["employee_id"] == "ADM-001-SUP"
    admin_id = data["id"]

    # Admin reads own profile
    resp_me = client.get("/api/v1/admins/me", headers=admin_headers)
    assert resp_me.status_code == 200
    assert resp_me.json()["user_id"] == 1

    # Admin reads profile by ID
    resp_id = client.get(f"/api/v1/admins/{admin_id}", headers=admin_headers)
    assert resp_id.status_code == 200
    assert resp_id.json()["employee_id"] == "ADM-001-SUP"


def test_admin_profile_forbidden_for_other_roles(client: TestClient, doctor_headers, patient_headers):
    """Doctor and Patient roles cannot access admin governance profiles (403 Forbidden)."""
    assert client.get("/api/v1/admins/me", headers=doctor_headers).status_code == 403
    assert client.get("/api/v1/admins/me", headers=patient_headers).status_code == 403
