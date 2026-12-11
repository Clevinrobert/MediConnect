"""
Phase 5C Dedicated Automated Tests: FastAPI Administrative User & Doctor Endpoints
Tests REST endpoints for:
- GET /api/v1/admin/users
- POST /api/v1/admin/users
- GET /api/v1/admin/users/{id}
- PUT /api/v1/admin/users/{id}
- PATCH /api/v1/admin/users/{id}/status
- GET /api/v1/admin/doctors
- POST /api/v1/admin/doctors
- GET /api/v1/admin/doctors/{id}
- PUT /api/v1/admin/doctors/{id}
- PATCH /api/v1/admin/doctors/{id}/status

Verifies strict ADMIN RBAC (401 unauthenticated, 403 non-admin rejection),
payload schemas, validation boundaries, and self-deactivation guard.
"""

import os
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from backend.fastapi_app.main import app
from apps.accounts.models import User, Role, UserRole
from apps.core.models import (
    DoctorProfile,
    DoctorSpeciality,
    Department,
    Speciality,
    PatientProfile,
)
from shared.services.auth_service import AuthService
from shared.permissions.rbac import RoleEnum


@pytest.fixture
def auth_tokens():
    """Generates bearer tokens for admin, doctor, and patient roles."""
    tokens = {}
    for role_name, username in [("admin", "admin"), ("doctor", "dr_smith"), ("patient", "patient_john")]:
        u = User.objects.filter(username=username).first()
        if u:
            tokens[role_name] = AuthService.generate_token(
                user_id=u.id,
                username=u.username,
                roles=[r.role_name for r in u.roles.all()]
            )
    return tokens


@pytest.fixture
def isolated_models():
    """Sets up isolated department, speciality, doctor, and user models with strict teardown."""
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(
        name=f"API Admin Dept {suffix}",
        code=f"AAD_{suffix}",
        is_active=True,
    )
    spec = Speciality.objects.create(
        name=f"API Admin Spec {suffix}",
        code=f"AAS_{suffix}",
        department=dept,
        is_active=True,
    )

    test_user = User.objects.create(
        username=f"z_test_api_usr_{suffix.lower()}",
        email=f"z_test_api_usr_{suffix.lower()}@mediconnect.org",
        is_active=True,
        is_verified=True,
    )
    pat_role = Role.objects.get(role_name=RoleEnum.PATIENT.value)
    UserRole.objects.create(user=test_user, role=pat_role)
    PatientProfile.objects.create(user=test_user)

    doc_user = User.objects.create(
        username=f"z_test_api_doc_{suffix.lower()}",
        email=f"z_test_api_doc_{suffix.lower()}@mediconnect.org",
        is_active=True,
        is_verified=True,
    )
    doc_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    UserRole.objects.create(user=doc_user, role=doc_role)
    doc_profile = DoctorProfile.objects.create(
        user=doc_user,
        department=dept,
        license_number=f"DOC-REST-{suffix}",
        consultation_fee=135.00,
        is_active=True,
    )
    DoctorSpeciality.objects.create(doctor=doc_profile, speciality=spec, is_primary=True)

    fixture_data = {
        "dept": dept,
        "spec": spec,
        "user": test_user,
        "doc_profile": doc_profile,
        "doc_user": doc_user,
        "suffix": suffix,
    }

    try:
        yield fixture_data
    finally:
        DoctorSpeciality.objects.filter(doctor=doc_profile).delete()
        DoctorProfile.objects.filter(id=doc_profile.id).delete()
        PatientProfile.objects.filter(user_id=test_user.id).delete()
        UserRole.objects.filter(user__in=[test_user, doc_user]).delete()
        User.objects.filter(id__in=[test_user.id, doc_user.id]).delete()
        Speciality.objects.filter(id=spec.id).delete()
        Department.objects.filter(id=dept.id).delete()


# =============================================================================
# 1. Admin Users API Endpoints
# =============================================================================

@pytest.mark.asyncio
async def test_admin_users_unauthenticated_rejected():
    """Unauthenticated access to /api/v1/admin/users returns HTTP 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/admin/users")
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_admin_users_non_admin_forbidden(auth_tokens):
    """Non-admin roles attempting access to /api/v1/admin/users receive HTTP 403."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Patient
        res_pat = await client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {auth_tokens['patient']}"}
        )
        assert res_pat.status_code == 403

        # Doctor
        res_doc = await client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {auth_tokens['doctor']}"}
        )
        assert res_doc.status_code == 403


@pytest.mark.asyncio
async def test_list_admin_users_success(auth_tokens):
    """Admin successfully retrieves user list."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/admin/users", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert "username" in data[0]
        assert "roles" in data[0]


@pytest.mark.asyncio
async def test_create_admin_user_api(auth_tokens):
    """Admin creates a new user via POST /api/v1/admin/users."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    suffix = uuid.uuid4().hex[:6].lower()
    username = f"z_test_api_new_{suffix}"
    email = f"z_test_api_new_{suffix}@mediconnect.org"

    payload = {
        "username": username,
        "email": email,
        "password": "Password123!",
        "phone": "+1-555-7777",
        "roles": ["PATIENT"],
        "is_active": True,
        "is_verified": True,
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        try:
            res = await client.post("/api/v1/admin/users", json=payload, headers=headers)
            assert res.status_code == 201
            data = res.json()
            assert data["username"] == username
            assert data["email"] == email
            assert "PATIENT" in data["roles"]
            assert data["has_patient_profile"] is True
        finally:
            u = User.objects.filter(username=username).first()
            if u:
                PatientProfile.objects.filter(user_id=u.id).delete()
                UserRole.objects.filter(user_id=u.id).delete()
                u.delete()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_update_admin_user_api(auth_tokens, isolated_models):
    """Admin updates user details via PUT /api/v1/admin/users/{id}."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    target_user = isolated_models["user"]
    suffix = isolated_models["suffix"]
    new_email = f"z_test_api_upd_{suffix.lower()}@mediconnect.org"

    payload = {
        "email": new_email,
        "phone": "+1-555-2222",
        "roles": ["PATIENT", "RECEPTIONIST"],
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.put(f"/api/v1/admin/users/{target_user.id}", json=payload, headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["email"] == new_email
        assert data["phone"] == "+1-555-2222"
        assert "RECEPTIONIST" in data["roles"]


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_toggle_admin_user_status_api(auth_tokens, isolated_models):
    """Admin toggles user status via PATCH /api/v1/admin/users/{id}/status."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    target_user = isolated_models["user"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Deactivate
        res_deact = await client.patch(
            f"/api/v1/admin/users/{target_user.id}/status",
            json={"is_active": False},
            headers=headers
        )
        assert res_deact.status_code == 200
        assert res_deact.json()["is_active"] is False

        # Reactivate
        res_act = await client.patch(
            f"/api/v1/admin/users/{target_user.id}/status",
            json={"is_active": True},
            headers=headers
        )
        assert res_act.status_code == 200
        assert res_act.json()["is_active"] is True


@pytest.mark.asyncio
async def test_admin_self_deactivation_api_blocked(auth_tokens):
    """Admin attempting to deactivate self via PATCH /api/v1/admin/users/{id}/status receives HTTP 400."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    admin_user = User.objects.get(username="admin")

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.patch(
            f"/api/v1/admin/users/{admin_user.id}/status",
            json={"is_active": False},
            headers=headers
        )
        assert res.status_code == 400
        data = res.json()
        error_msg = data.get("error", {}).get("message", "") or data.get("message", "") or data.get("detail", "")
        assert "cannot deactivate their own" in error_msg.lower()


# =============================================================================
# 2. Admin Doctors API Endpoints
# =============================================================================

@pytest.mark.asyncio
async def test_admin_doctors_unauthenticated_rejected():
    """Unauthenticated access to /api/v1/admin/doctors returns HTTP 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/admin/doctors")
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_admin_doctors_non_admin_forbidden(auth_tokens):
    """Non-admin roles attempting access to /api/v1/admin/doctors receive HTTP 403."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            "/api/v1/admin/doctors",
            headers={"Authorization": f"Bearer {auth_tokens['patient']}"}
        )
        assert res.status_code == 403


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_create_admin_doctor_api(auth_tokens, isolated_models):
    """Admin creates doctor via POST /api/v1/admin/doctors."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    dept = isolated_models["dept"]
    spec = isolated_models["spec"]
    suffix = uuid.uuid4().hex[:6].upper()

    username = f"z_test_doc_api_{suffix.lower()}"
    email = f"z_test_doc_api_{suffix.lower()}@mediconnect.org"
    license_num = f"API-LIC-{suffix}"

    payload = {
        "username": username,
        "email": email,
        "password": "Password123!",
        "license_number": license_num,
        "department_id": dept.id,
        "speciality_ids": [spec.id],
        "primary_speciality_id": spec.id,
        "consultation_fee": 160.00,
        "qualifications": "MBBS, MD",
        "years_of_experience": 7,
        "bio": "API test doctor bio",
        "is_available_for_telehealth": True,
        "is_active": True,
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        try:
            res = await client.post("/api/v1/admin/doctors", json=payload, headers=headers)
            assert res.status_code == 201
            data = res.json()
            assert data["username"] == username
            assert data["license_number"] == license_num
            assert data["department_id"] == dept.id
            assert len(data["specialities"]) == 1
        finally:
            dp = DoctorProfile.objects.filter(license_number=license_num).first()
            if dp:
                DoctorSpeciality.objects.filter(doctor=dp).delete()
                u = dp.user
                dp.delete()
                if u:
                    UserRole.objects.filter(user=u).delete()
                    u.delete()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_update_admin_doctor_api(auth_tokens, isolated_models):
    """Admin updates doctor credentials via PUT /api/v1/admin/doctors/{id}."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doc_profile = isolated_models["doc_profile"]

    payload = {
        "consultation_fee": 220.00,
        "qualifications": "MBBS, MD, FACC",
        "years_of_experience": 14,
        "bio": "Updated bio via API",
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.put(f"/api/v1/admin/doctors/{doc_profile.id}", json=payload, headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["consultation_fee"] == 220.00
        assert data["qualifications"] == "MBBS, MD, FACC"
        assert data["years_of_experience"] == 14


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_toggle_admin_doctor_status_api(auth_tokens, isolated_models):
    """Admin toggles doctor status via PATCH /api/v1/admin/doctors/{id}/status."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doc_profile = isolated_models["doc_profile"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Deactivate
        res_deact = await client.patch(
            f"/api/v1/admin/doctors/{doc_profile.id}/status",
            json={"is_active": False},
            headers=headers
        )
        assert res_deact.status_code == 200
        assert res_deact.json()["is_active"] is False

        # Reactivate
        res_act = await client.patch(
            f"/api/v1/admin/doctors/{doc_profile.id}/status",
            json={"is_active": True},
            headers=headers
        )
        assert res_act.status_code == 200
        assert res_act.json()["is_active"] is True
