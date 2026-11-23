"""
User Administration & Lifecycle Integration Tests
Tests administrative user creation, listing, role modification, and self-deactivation protection.
"""


def test_admin_create_doctor_account(client, admin_user):
    """Admin provisions a new doctor account with DOCTOR role."""
    payload = {
        "username": "dr.watson",
        "email": "watson@hospital.org",
        "password": "DoctorSecurePass123!",
        "roles": ["DOCTOR"],
        "phone": "+15553334444",
        "is_active": True,
        "is_verified": True,
    }
    response = client.post("/api/v1/admin/users", json=payload, headers=admin_user["headers"])
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == "dr.watson"
    assert "DOCTOR" in data["roles"]
    assert data["is_verified"] is True


def test_admin_list_users_with_filtering(client, admin_user, doctor_user, patient_user):
    """Admin lists users and filters by role."""
    # List all users
    response = client.get("/api/v1/admin/users", headers=admin_user["headers"])
    assert response.status_code == 200
    users = response.json()
    assert len(users) >= 3

    # Filter by role DOCTOR
    doc_resp = client.get("/api/v1/admin/users?role=DOCTOR", headers=admin_user["headers"])
    assert doc_resp.status_code == 200
    doc_users = doc_resp.json()
    assert any(u["username"] == "doctor_test" for u in doc_users)
    assert not any(u["username"] == "patient_test" for u in doc_users)


def test_admin_get_user_by_id(client, admin_user, patient_user):
    """Admin retrieves specific user details by ID."""
    p_id = patient_user["user"].id
    response = client.get(f"/api/v1/admin/users/{p_id}", headers=admin_user["headers"])
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == p_id
    assert data["username"] == "patient_test"


def test_admin_update_user_roles(client, admin_user, patient_user):
    """Admin promotes a patient to RECEPTIONIST."""
    p_id = patient_user["user"].id
    payload = {
        "roles": ["RECEPTIONIST"]
    }
    response = client.put(f"/api/v1/admin/users/{p_id}", json=payload, headers=admin_user["headers"])
    assert response.status_code == 200
    data = response.json()
    assert "RECEPTIONIST" in data["roles"]
    assert "PATIENT" not in data["roles"]


def test_admin_deactivate_patient(client, admin_user, patient_user):
    """Admin deactivates patient account, preventing subsequent login."""
    p_id = patient_user["user"].id
    response = client.patch(
        f"/api/v1/admin/users/{p_id}/status",
        json={"is_active": False},
        headers=admin_user["headers"]
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # Verify deactivated user cannot log in
    login_resp = client.post("/api/v1/auth/token", json={
        "username": "patient_test",
        "password": "PatientPass123!"
    })
    assert login_resp.status_code == 401


def test_admin_self_deactivation_guard(client, admin_user):
    """Admin attempting to deactivate their own account is rejected to prevent system lockout."""
    admin_id = admin_user["user"].id
    response = client.patch(
        f"/api/v1/admin/users/{admin_id}/status",
        json={"is_active": False},
        headers=admin_user["headers"]
    )
    assert response.status_code == 400
    assert "cannot deactivate their own account" in response.json()["detail"]

