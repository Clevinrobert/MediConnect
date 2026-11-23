"""
User Registration & Login Integration Tests
Tests self-service patient registration, duplicate rejection, login, and /me profile retrieval.
"""


def test_patient_registration_success(client):
    """Patient registers successfully and receives 201 with PATIENT role."""
    payload = {
        "username": "newpatient",
        "email": "newpatient@hospital.org",
        "password": "SecurePassword123!",
        "phone": "+15559876543",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == "newpatient"
    assert data["email"] == "newpatient@hospital.org"
    assert "PATIENT" in data["roles"]
    assert data["is_active"] is True


def test_registration_duplicate_username_rejected(client, patient_user):
    """Attempting to register with existing username returns 400 Bad Request."""
    payload = {
        "username": "patient_test",  # Already exists from fixture
        "email": "different@hospital.org",
        "password": "SecurePassword123!",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 400
    assert "already taken" in response.json()["detail"]


def test_registration_duplicate_email_rejected(client, patient_user):
    """Attempting to register with existing email returns 400 Bad Request."""
    payload = {
        "username": "uniquename",
        "email": "patient@mediconnect.com",  # Already exists from fixture
        "password": "SecurePassword123!",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 400
    assert "already registered" in response.json()["detail"]


def test_registration_weak_password_rejected(client):
    """Weak password fails validation with 400 Bad Request."""
    payload = {
        "username": "gooduser",
        "email": "gooduser@hospital.org",
        "password": "short",  # Less than 8 characters
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422 or response.status_code == 400


def test_login_success_with_username(client, patient_user):
    """User can log in using their username and receive a valid token."""
    response = client.post("/api/v1/auth/token", json={
        "username": "patient_test",
        "password": "PatientPass123!"
    })
    assert response.status_code == 200
    data = response.json()
    assert "token" in data
    assert data["token_type"] == "Bearer"
    assert data["user"]["username"] == "patient_test"
    assert "PATIENT" in data["user"]["roles"]


def test_login_success_with_email(client, patient_user):
    """User can log in using their email address and receive a valid token."""
    response = client.post("/api/v1/auth/token", json={
        "username": "patient@mediconnect.com",
        "password": "PatientPass123!"
    })
    assert response.status_code == 200
    data = response.json()
    assert "token" in data
    assert data["user"]["email"] == "patient@mediconnect.com"


def test_login_wrong_password_fails(client, patient_user):
    """Login with wrong password returns 401 Unauthorized."""
    response = client.post("/api/v1/auth/token", json={
        "username": "patient_test",
        "password": "WrongPassword!"
    })
    assert response.status_code == 401
    assert "Invalid username/email or password" in response.json()["detail"]


def test_get_me_profile_with_valid_token(client, patient_user):
    """GET /api/v1/auth/me returns profile for valid Bearer token."""
    response = client.get("/api/v1/auth/me", headers=patient_user["headers"])
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "patient_test"
    assert data["email"] == "patient@mediconnect.com"
    assert "PATIENT" in data["roles"]


def test_get_me_profile_without_token_fails(client):
    """GET /api/v1/auth/me without token returns 401 Unauthorized or 403 Forbidden."""
    response = client.get("/api/v1/auth/me")
    assert response.status_code in (401, 403)
