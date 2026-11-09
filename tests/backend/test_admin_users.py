"""
Phase 5C Dedicated Automated Tests: Hospital User Account Management
Tests administrative user lifecycle, role provisioning, credential validation,
active/inactive status toggling, self-deactivation protection, and clinical record preservation.
"""

import os
import uuid
import pytest
from backend.fastapi_app.main import app
from django.test import Client
from apps.accounts.models import User, Role, UserRole
from apps.core.models import (
    PatientProfile,
    DoctorProfile,
    ReceptionistProfile,
    Department,
    Appointment,
    Consultation,
)
from shared.permissions.rbac import RoleEnum
from shared.services.user_service import UserService
from shared.services.auth_service import AuthService


@pytest.fixture
def auth_client():
    return Client()


@pytest.fixture
def test_users():
    """Provides standard role users for testing."""
    admin_user = User.objects.filter(username="admin").first()
    doctor_user = User.objects.filter(username="dr_smith").first()
    patient_user = User.objects.filter(username="patient_john").first()
    receptionist_user = User.objects.filter(username="receptionist_mary").first()
    return {
        "admin": admin_user,
        "doctor": doctor_user,
        "patient": patient_user,
        "receptionist": receptionist_user,
    }


@pytest.fixture
def test_user_fixture():
    """Provides an isolated test user with guaranteed cleanup."""
    suffix = uuid.uuid4().hex[:6]
    username = f"z_test_usr_{suffix}"
    email = f"z_test_usr_{suffix}@mediconnect.org"

    user_dict = UserService.admin_create_user(
        username=username,
        email=email,
        password="TestPassword123!",
        roles=[RoleEnum.PATIENT.value],
        phone="+1-555-0101",
        is_active=True,
        is_verified=True,
    )
    user_obj = User.objects.get(id=user_dict["id"])

    yield {
        "user_dict": user_dict,
        "user": user_obj,
        "suffix": suffix,
    }

    # Strict teardown targeting only this fixture's created records
    PatientProfile.objects.filter(user_id=user_obj.id).delete()
    DoctorProfile.objects.filter(user_id=user_obj.id).delete()
    ReceptionistProfile.objects.filter(user_id=user_obj.id).delete()
    UserRole.objects.filter(user_id=user_obj.id).delete()
    User.objects.filter(id=user_obj.id).delete()


# =============================================================================
# 1. RBAC & Access Control
# =============================================================================

def test_unauthenticated_user_redirected_from_admin_users(auth_client):
    """Anonymous requests to /admin/users/ must redirect to login."""
    res_get = auth_client.get("/admin/users/")
    assert res_get.status_code == 302
    assert "/login/?next=/admin/users/" in res_get["Location"]

    res_post = auth_client.post("/admin/users/", {"action": "create_user", "username": "bad"})
    assert res_post.status_code == 302
    assert "/login/?next=/admin/users/" in res_post["Location"]


def test_patient_cannot_access_admin_users(auth_client, test_users):
    """Patients cannot access administrative user management."""
    auth_client.force_login(test_users["patient"])
    res = auth_client.get("/admin/users/")
    assert res.status_code == 302
    assert res["Location"] == "/patient/dashboard/"


def test_doctor_cannot_access_admin_users(auth_client, test_users):
    """Doctors cannot access administrative user management."""
    auth_client.force_login(test_users["doctor"])
    res = auth_client.get("/admin/users/")
    assert res.status_code == 302
    assert res["Location"] == "/doctor/dashboard/"


def test_receptionist_cannot_access_admin_users(auth_client, test_users):
    """Receptionists cannot access administrative user management."""
    auth_client.force_login(test_users["receptionist"])
    res = auth_client.get("/admin/users/")
    assert res.status_code == 302
    assert res["Location"] == "/receptionist/dashboard/"


def test_admin_can_access_admin_users_page(auth_client, test_users):
    """Hospital Administrator accesses /admin/users/ with HTTP 200."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/admin/users/")
    assert res.status_code == 200
    content = res.content.decode("utf-8")
    assert "User Account Management" in content
    assert "Total Users" in content


# =============================================================================
# 2. User Lifecycle: Creation & Profile Auto-Provisioning
# =============================================================================

def test_admin_create_patient_user(auth_client, test_users):
    """Admin creates a patient user; PatientProfile is auto-provisioned."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6]
    username = f"z_test_pat_{suffix}"
    email = f"z_test_pat_{suffix}@mediconnect.org"

    try:
        res = auth_client.post("/admin/users/", {
            "action": "create_user",
            "username": username,
            "email": email,
            "password": "SecurePassword123!",
            "phone": "+1-555-0202",
            "roles": ["PATIENT"],
            "is_active": "true",
            "is_verified": "true",
        })
        assert res.status_code == 302

        created_user = User.objects.filter(username=username).first()
        assert created_user is not None
        assert created_user.email == email
        assert created_user.is_active is True
        assert "PATIENT" in created_user.role_names
        assert hasattr(created_user, "patient_profile")
        assert created_user.patient_profile is not None
    finally:
        u = User.objects.filter(username=username).first()
        if u:
            PatientProfile.objects.filter(user_id=u.id).delete()
            UserRole.objects.filter(user_id=u.id).delete()
            u.delete()


def test_admin_create_multi_role_user(auth_client, test_users):
    """Admin creates user with both DOCTOR and PATIENT roles; both profiles are provisioned."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6]
    username = f"z_test_multi_{suffix}"
    email = f"z_test_multi_{suffix}@mediconnect.org"

    try:
        res = auth_client.post("/admin/users/", {
            "action": "create_user",
            "username": username,
            "email": email,
            "password": "MultiPassword123!",
            "roles": ["PATIENT", "DOCTOR"],
            "is_active": "true",
            "is_verified": "true",
        })
        assert res.status_code == 302

        u = User.objects.filter(username=username).first()
        assert u is not None
        assert "PATIENT" in u.role_names
        assert "DOCTOR" in u.role_names
        assert hasattr(u, "patient_profile")
        assert hasattr(u, "doctor_profile")
    finally:
        u = User.objects.filter(username=username).first()
        if u:
            PatientProfile.objects.filter(user_id=u.id).delete()
            DoctorProfile.objects.filter(user_id=u.id).delete()
            UserRole.objects.filter(user_id=u.id).delete()
            u.delete()


def test_duplicate_username_rejected(auth_client, test_users, test_user_fixture):
    """Attempting to create a user with an existing username is rejected."""
    auth_client.force_login(test_users["admin"])
    existing_username = test_user_fixture["user"].username

    res = auth_client.post("/admin/users/", {
        "action": "create_user",
        "username": existing_username,
        "email": "different_email@mediconnect.org",
        "password": "Password123!",
        "roles": ["PATIENT"],
    })
    assert res.status_code == 302
    # Verify no second user was created with this username
    assert User.objects.filter(username=existing_username).count() == 1


def test_duplicate_email_rejected(auth_client, test_users, test_user_fixture):
    """Attempting to create a user with an existing email is rejected."""
    auth_client.force_login(test_users["admin"])
    existing_email = test_user_fixture["user"].email

    res = auth_client.post("/admin/users/", {
        "action": "create_user",
        "username": "z_test_unique_user",
        "email": existing_email,
        "password": "Password123!",
        "roles": ["PATIENT"],
    })
    assert res.status_code == 302
    assert User.objects.filter(email=existing_email).count() == 1


# =============================================================================
# 3. User Editing & Role Updates
# =============================================================================

def test_admin_edit_user_details(auth_client, test_users, test_user_fixture):
    """Admin updates email, phone, and role assignments for an existing user."""
    auth_client.force_login(test_users["admin"])
    target_user = test_user_fixture["user"]
    suffix = test_user_fixture["suffix"]
    new_email = f"z_test_usr_updated_{suffix}@mediconnect.org"

    res = auth_client.post("/admin/users/", {
        "action": "edit_user",
        "user_id": target_user.id,
        "email": new_email,
        "phone": "+1-555-9999",
        "roles": ["PATIENT", "RECEPTIONIST"],
        "is_active": "true",
        "is_verified": "true",
    })
    assert res.status_code == 302

    target_user.refresh_from_db()
    assert target_user.email == new_email
    assert target_user.phone == "+1-555-9999"
    assert "RECEPTIONIST" in target_user.role_names
    assert hasattr(target_user, "receptionist_profile")


# =============================================================================
# 4. Status Toggling & Self-Deactivation Guard
# =============================================================================

def test_admin_toggle_user_status(auth_client, test_users, test_user_fixture):
    """Admin deactivates and then reactivates a user account."""
    auth_client.force_login(test_users["admin"])
    target_user = test_user_fixture["user"]

    # Deactivate
    res_deact = auth_client.post("/admin/users/", {
        "action": "toggle_user_status",
        "user_id": target_user.id,
        "target_status": "false",
    })
    assert res_deact.status_code == 302
    target_user.refresh_from_db()
    assert target_user.is_active is False

    # Reactivate
    res_act = auth_client.post("/admin/users/", {
        "action": "toggle_user_status",
        "user_id": target_user.id,
        "target_status": "true",
    })
    assert res_act.status_code == 302
    target_user.refresh_from_db()
    assert target_user.is_active is True


def test_admin_cannot_deactivate_self(auth_client, test_users):
    """An administrator cannot deactivate their own user account."""
    auth_client.force_login(test_users["admin"])
    admin_user = test_users["admin"]

    res = auth_client.post("/admin/users/", {
        "action": "toggle_user_status",
        "user_id": admin_user.id,
        "target_status": "false",
    })
    assert res.status_code == 302

    admin_user.refresh_from_db()
    assert admin_user.is_active is True, "Admin user must remain active"


def test_deactivated_user_cannot_authenticate(test_user_fixture):
    """A deactivated user cannot authenticate via Django authentication backend."""
    from django.contrib.auth import authenticate
    target_user = test_user_fixture["user"]

    # Active user can authenticate
    auth_res = authenticate(username=target_user.username, password="TestPassword123!")
    assert auth_res is not None
    assert auth_res.id == target_user.id

    # Deactivate
    UserService.toggle_user_status(target_user.id, is_active=False)
    target_user.refresh_from_db()
    assert target_user.is_active is False

    # Deactivated user cannot authenticate
    auth_res_deact = authenticate(username=target_user.username, password="TestPassword123!")
    assert auth_res_deact is None


# =============================================================================
# 5. Non-Destructive Data Retention
# =============================================================================

def test_deactivation_preserves_clinical_records(test_users, test_user_fixture):
    """
    Deactivating a user account does NOT delete or orphan historical clinical records.
    """
    target_user = test_user_fixture["user"]
    pat_profile = target_user.patient_profile
    doc_profile = DoctorProfile.objects.get(user__username="dr_smith")

    # Create an appointment for this patient
    from datetime import date, time
    apt = Appointment.objects.create(
        patient=pat_profile,
        doctor=doc_profile,
        appointment_date=date(2026, 12, 1),
        start_time=time(10, 0),
        end_time=time(10, 30),
        status="CONFIRMED",
        appointment_type="IN_PERSON",
    )

    try:
        # Deactivate user
        UserService.toggle_user_status(target_user.id, is_active=False)
        target_user.refresh_from_db()
        assert target_user.is_active is False

        # Verify appointment and patient profile remain intact
        assert Appointment.objects.filter(id=apt.id).exists()
        reloaded_apt = Appointment.objects.get(id=apt.id)
        assert reloaded_apt.patient_id == pat_profile.id
        assert PatientProfile.objects.filter(id=pat_profile.id).exists()
    finally:
        apt.delete()
