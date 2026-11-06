"""
Backend Authentication Tests
Validates token contract, password hashing, RBAC permissions, and protected routes.
"""

import os
import pytest
from httpx import AsyncClient, ASGITransport
from backend.fastapi_app.main import app
from backend.shared.services.auth_service import AuthService
from backend.shared.permissions.rbac import RoleEnum, has_role, require_role, get_role_redirect_url
from backend.shared.utils.validators import (
    validate_email_format,
    validate_username_format,
    validate_password_strength,
    validate_phone_format
)


@pytest.mark.asyncio
async def test_auth_me_unauthorized_without_header():
    """Verify accessing /api/v1/auth/me without header returns HTTP 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401
        data = response.json()
        assert data["success"] is False
        assert data["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_auth_me_unauthorized_with_invalid_token():
    """Verify accessing /api/v1/auth/me with invalid bearer token returns HTTP 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"Authorization": "Bearer invalid.token.payload"}
        response = await client.get("/api/v1/auth/me", headers=headers)
        assert response.status_code == 401
        data = response.json()
        assert data["success"] is False


@pytest.mark.asyncio
async def test_auth_token_generation_and_validation():
    """Verify shared AuthService token creation and decoding contract."""
    token = AuthService.generate_token(
        user_id=42,
        username="dr_smith",
        roles=[RoleEnum.DOCTOR.value],
        expires_in_seconds=3600
    )
    assert token is not None
    assert "." in token

    is_valid, payload, error_msg = AuthService.decode_and_validate_token(token)
    assert is_valid is True
    assert error_msg is None
    assert payload["sub"] == "42"
    assert payload["username"] == "dr_smith"
    assert payload["roles"] == ["DOCTOR"]


@pytest.mark.asyncio
async def test_auth_me_with_valid_bearer_token():
    """Verify /api/v1/auth/me succeeds and returns user profile with valid signed token."""
    token = AuthService.generate_token(
        user_id=101,
        username="jane_patient",
        roles=[RoleEnum.PATIENT.value],
        expires_in_seconds=3600
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"Authorization": f"Bearer {token}"}
        response = await client.get("/api/v1/auth/me", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == 101
        assert data["username"] == "jane_patient"
        assert RoleEnum.PATIENT.value in data["roles"]


def test_password_hashing_and_verification():
    """Verify PBKDF2 password hashing matches verification logic."""
    raw_pw = "MediPass123!"
    hashed = AuthService.hash_password(raw_pw)
    assert hashed != raw_pw
    assert AuthService.verify_password(raw_pw, hashed) is True
    assert AuthService.verify_password("WrongPass123!", hashed) is False


def test_rbac_matrix_permissions():
    """Verify role-based access control matrix."""
    # Patient role checks
    assert has_role([RoleEnum.PATIENT.value], [RoleEnum.PATIENT.value]) is True
    assert has_role([RoleEnum.PATIENT.value], [RoleEnum.DOCTOR.value]) is False

    # Doctor role checks
    assert has_role([RoleEnum.DOCTOR.value], [RoleEnum.DOCTOR.value]) is True
    assert has_role([RoleEnum.DOCTOR.value], [RoleEnum.ADMIN.value]) is False

    # Admin role has universal access
    assert has_role([RoleEnum.ADMIN.value], [RoleEnum.PATIENT.value]) is True
    assert has_role([RoleEnum.ADMIN.value], [RoleEnum.DOCTOR.value]) is True
    assert has_role([RoleEnum.ADMIN.value], [RoleEnum.ADMIN.value]) is True

    # Role redirection mappings
    assert get_role_redirect_url([RoleEnum.PATIENT.value]) == "/patient/dashboard/"
    assert get_role_redirect_url([RoleEnum.DOCTOR.value]) == "/doctor/dashboard/"
    assert get_role_redirect_url([RoleEnum.RECEPTIONIST.value]) == "/receptionist/dashboard/"
    assert get_role_redirect_url([RoleEnum.ADMIN.value]) == "/admin/dashboard/"

    # Clinical privacy boundaries
    from backend.shared.permissions.rbac import can_access_clinical_data
    assert can_access_clinical_data(["ADMIN"], is_assigned_doctor=False, is_patient_owner=False) is False
    assert can_access_clinical_data(["RECEPTIONIST"], is_assigned_doctor=False, is_patient_owner=False) is False
    assert can_access_clinical_data(["DOCTOR"], is_assigned_doctor=True, is_patient_owner=False) is True
    assert can_access_clinical_data(["PATIENT"], is_assigned_doctor=False, is_patient_owner=True) is True


def test_shared_validators():
    """Verify shared input validators."""
    # Email
    assert validate_email_format("test@mediconnect.org")[0] is True
    assert validate_email_format("invalid-email")[0] is False

    # Username
    assert validate_username_format("dr_house")[0] is True
    assert validate_username_format("ab")[0] is False  # too short

    # Password strength
    assert validate_password_strength("StrongPass1")[0] is True
    assert validate_password_strength("short1")[0] is False  # < 8 chars
    assert validate_password_strength("alllowercase1")[0] is False  # no uppercase


def test_django_portal_views_and_access_controls():
    """Verify Django web views, template rendering, and role protections."""
    from django.test import Client
    from apps.accounts.models import User, Role, UserRole

    client = Client()

    # Public routes render templates
    login_resp = client.get("/login/")
    assert login_resp.status_code == 200
    assert b"Sign In to MediConnect" in login_resp.content

    register_resp = client.get("/register/")
    assert register_resp.status_code == 200
    assert b"Create Patient Account" in register_resp.content

    # Unauthenticated access to protected dashboards redirects to login
    patient_dash_resp = client.get("/patient/dashboard/")
    assert patient_dash_resp.status_code == 302
    assert "/login/?next=/patient/dashboard/" in patient_dash_resp["Location"]

    doctor_dash_resp = client.get("/doctor/dashboard/")
    assert doctor_dash_resp.status_code == 302
    assert "/login/?next=/doctor/dashboard/" in doctor_dash_resp["Location"]

    admin_dash_resp = client.get("/admin/dashboard/")
    assert admin_dash_resp.status_code == 302
    assert "/login/?next=/admin/dashboard/" in admin_dash_resp["Location"]

    receptionist_dash_resp = client.get("/receptionist/dashboard/")
    assert receptionist_dash_resp.status_code == 302
    assert "/login/?next=/receptionist/dashboard/" in receptionist_dash_resp["Location"]

    # Authenticated patient user access
    User.objects.filter(username__in=["verified_patient", "verified_rec"]).delete()
    patient_user = User.objects.create_user(
        username="verified_patient",
        email="patient_view@mediconnect.org",
        password="PatientPass123!"
    )
    patient_role = Role.objects.get(role_name="PATIENT")
    UserRole.objects.create(user=patient_user, role=patient_role)

    # Authenticated receptionist user access
    receptionist_user = User.objects.create_user(
        username="verified_rec",
        email="rec_view@mediconnect.org",
        password="RecPass123!"
    )
    rec_role = Role.objects.get(role_name="RECEPTIONIST")
    UserRole.objects.create(user=receptionist_user, role=rec_role)

    try:
        # Patient session tests
        client.force_login(patient_user)

        # Allowed: Patient Portal
        p_resp = client.get("/patient/dashboard/")
        assert p_resp.status_code == 200
        assert b"Patient Portal Dashboard" in p_resp.content

        # Denied: Patient accessing Doctor Portal is redirected
        denied_doc = client.get("/doctor/dashboard/")
        assert denied_doc.status_code == 302
        assert denied_doc["Location"] == "/patient/dashboard/"

        # Denied: Patient accessing Receptionist Portal is redirected
        denied_rec = client.get("/receptionist/dashboard/")
        assert denied_rec.status_code == 302
        assert denied_rec["Location"] == "/patient/dashboard/"

        # Receptionist session tests
        client.force_login(receptionist_user)

        # Allowed: Receptionist Portal
        r_resp = client.get("/receptionist/dashboard/")
        assert r_resp.status_code == 200
        assert b"Front-Desk &amp; Receptionist Portal" in r_resp.content or b"Front-Desk & Receptionist Portal" in r_resp.content

        # Denied: Receptionist accessing Doctor Portal is redirected
        denied_rec_doc = client.get("/doctor/dashboard/")
        assert denied_rec_doc.status_code == 302
        assert denied_rec_doc["Location"] == "/receptionist/dashboard/"

        # Denied: Receptionist accessing Admin Portal is redirected
        denied_rec_adm = client.get("/admin/dashboard/")
        assert denied_rec_adm.status_code == 302
        assert denied_rec_adm["Location"] == "/receptionist/dashboard/"
    finally:
        User.objects.filter(username__in=["verified_patient", "verified_rec"]).delete()

