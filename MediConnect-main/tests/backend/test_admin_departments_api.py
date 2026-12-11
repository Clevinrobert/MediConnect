"""
Phase 5B Remediation Tests: FastAPI Administrative Department & Speciality Endpoints
Provides dedicated HTTP-level integration tests for the six administrative REST endpoints:
- PUT /api/v1/departments/{id}
- PATCH /api/v1/departments/{id}/status
- PUT /api/v1/specialities/{id}
- PATCH /api/v1/specialities/{id}/status
- POST /api/v1/doctors/{id}/department
- POST /api/v1/doctors/{id}/specialities

Verifies ADMIN authorization, 401 unauthenticated, 403 non-admin rejection,
resource validation, and database state integrity.
"""

import os
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from backend.fastapi_app.main import app
from apps.accounts.models import User
from apps.core.models import Department, Speciality, DoctorProfile, DoctorSpeciality
from shared.services.auth_service import AuthService

pytestmark = pytest.mark.django_db(transaction=True)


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
def setup_models():
    """Creates isolated departments, specialities, and doctor profile for API testing."""
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(
        name=f"API Dept {suffix}",
        code=f"APD_{suffix}",
        description="API Test Department",
        is_active=True
    )
    inactive_dept = Department.objects.create(
        name=f"Inactive API Dept {suffix}",
        code=f"IAD_{suffix}",
        description="Inactive API Test Department",
        is_active=False
    )
    spec = Speciality.objects.create(
        name=f"API Spec {suffix}",
        code=f"APS_{suffix}",
        department=dept,
        description="API Test Speciality",
        is_active=True
    )
    inactive_spec = Speciality.objects.create(
        name=f"Inactive API Spec {suffix}",
        code=f"IAS_{suffix}",
        department=dept,
        description="Inactive API Speciality",
        is_active=False
    )
    user_doc = User.objects.create(
        username=f"z_test_doc_api_{suffix}",
        email=f"z_test_doc_api_{suffix}@mediconnect.org",
        is_active=True
    )
    doctor = DoctorProfile.objects.create(
        user=user_doc,
        department=dept,
        license_number=f"DOC-API-{suffix}",
        consultation_fee=150.00,
        is_active=True
    )
    fixture_data = {
        "dept": dept,
        "inactive_dept": inactive_dept,
        "spec": spec,
        "inactive_spec": inactive_spec,
        "doctor": doctor,
        "suffix": suffix,
    }

    try:
        yield fixture_data
    finally:
        DoctorSpeciality.objects.filter(doctor=doctor).delete()
        DoctorProfile.objects.filter(id=doctor.id).delete()
        User.objects.filter(id=user_doc.id).delete()
        Speciality.objects.filter(id__in=[spec.id, inactive_spec.id]).delete()
        Department.objects.filter(id__in=[dept.id, inactive_dept.id]).delete()


# =============================================================================
# 1. PUT /api/v1/departments/{id}
# =============================================================================

@pytest.mark.asyncio
async def test_update_department_admin_success(auth_tokens, setup_models):
    """Admin can update department name, code, description."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    dept = setup_models["dept"]
    suffix = setup_models["suffix"]

    payload = {
        "name": f"Updated Dept {suffix}",
        "code": f"UPD_{suffix}",
        "description": "Updated clinical mandate"
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.put(f"/api/v1/departments/{dept.id}", json=payload, headers=headers)
        assert res.status_code == 200
        dept.refresh_from_db()
        assert dept.name == f"Updated Dept {suffix}"
        assert dept.code == f"UPD_{suffix}"


@pytest.mark.asyncio
async def test_update_department_security_enforcement(auth_tokens, setup_models):
    """Unauthenticated (401) and non-admin (403) requests to update department are rejected."""
    transport = ASGITransport(app=app)
    dept = setup_models["dept"]
    payload = {"name": "Hacked Name"}

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Anonymous -> 401
        res_anon = await client.put(f"/api/v1/departments/{dept.id}", json=payload)
        assert res_anon.status_code == 401

        # 2. Doctor -> 403
        res_doc = await client.put(
            f"/api/v1/departments/{dept.id}",
            json=payload,
            headers={"Authorization": f"Bearer {auth_tokens['doctor']}"}
        )
        assert res_doc.status_code == 403

        # 3. Patient -> 403
        res_pat = await client.put(
            f"/api/v1/departments/{dept.id}",
            json=payload,
            headers={"Authorization": f"Bearer {auth_tokens['patient']}"}
        )
        assert res_pat.status_code == 403


@pytest.mark.asyncio
async def test_update_department_invalid_id_rejected(auth_tokens):
    """Updating a non-existent department ID returns 400."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.put("/api/v1/departments/999999", json={"name": "Ghost Dept"}, headers=headers)
        assert res.status_code == 400


# =============================================================================
# 2. PATCH /api/v1/departments/{id}/status
# =============================================================================

@pytest.mark.asyncio
async def test_set_department_status_admin_success(auth_tokens, setup_models):
    """Admin can toggle department active status."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    dept = setup_models["dept"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Deactivate
        res = await client.patch(
            f"/api/v1/departments/{dept.id}/status",
            json={"is_active": False},
            headers=headers
        )
        assert res.status_code == 200
        dept.refresh_from_db()
        assert dept.is_active is False

        # Reactivate
        res_re = await client.patch(
            f"/api/v1/departments/{dept.id}/status",
            json={"is_active": True},
            headers=headers
        )
        assert res_re.status_code == 200
        dept.refresh_from_db()
        assert dept.is_active is True


@pytest.mark.asyncio
async def test_set_department_status_security(auth_tokens, setup_models):
    """Non-admin and anonymous requests to toggle department status are rejected."""
    transport = ASGITransport(app=app)
    dept = setup_models["dept"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res_anon = await client.patch(f"/api/v1/departments/{dept.id}/status", json={"is_active": False})
        assert res_anon.status_code == 401

        res_pat = await client.patch(
            f"/api/v1/departments/{dept.id}/status",
            json={"is_active": False},
            headers={"Authorization": f"Bearer {auth_tokens['patient']}"}
        )
        assert res_pat.status_code == 403


# =============================================================================
# 3. PUT /api/v1/specialities/{id}
# =============================================================================

@pytest.mark.asyncio
async def test_update_speciality_admin_success(auth_tokens, setup_models):
    """Admin can update speciality details and parent department."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    spec = setup_models["spec"]
    suffix = setup_models["suffix"]

    payload = {
        "name": f"Renamed Spec {suffix}",
        "code": f"RSP_{suffix}",
        "description": "Updated sub-speciality scope"
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.put(f"/api/v1/specialities/{spec.id}", json=payload, headers=headers)
        assert res.status_code == 200
        spec.refresh_from_db()
        assert spec.name == f"Renamed Spec {suffix}"


@pytest.mark.asyncio
async def test_update_speciality_rejects_inactive_department(auth_tokens, setup_models):
    """Updating speciality to assign an inactive department must be rejected."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    spec = setup_models["spec"]
    inactive_dept = setup_models["inactive_dept"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.put(
            f"/api/v1/specialities/{spec.id}",
            json={"department_id": inactive_dept.id},
            headers=headers
        )
        assert res.status_code == 400


@pytest.mark.asyncio
async def test_update_speciality_security(auth_tokens, setup_models):
    """Non-admin and anonymous requests to update speciality are rejected."""
    transport = ASGITransport(app=app)
    spec = setup_models["spec"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res_anon = await client.put(f"/api/v1/specialities/{spec.id}", json={"name": "Hacked"})
        assert res_anon.status_code == 401

        res_doc = await client.put(
            f"/api/v1/specialities/{spec.id}",
            json={"name": "Hacked"},
            headers={"Authorization": f"Bearer {auth_tokens['doctor']}"}
        )
        assert res_doc.status_code == 403


# =============================================================================
# 4. PATCH /api/v1/specialities/{id}/status
# =============================================================================

@pytest.mark.asyncio
async def test_set_speciality_status_admin_success(auth_tokens, setup_models):
    """Admin can deactivate and reactivate a speciality."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    spec = setup_models["spec"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Deactivate
        res = await client.patch(
            f"/api/v1/specialities/{spec.id}/status",
            json={"is_active": False},
            headers=headers
        )
        assert res.status_code == 200
        spec.refresh_from_db()
        assert spec.is_active is False

        # Reactivate
        res_re = await client.patch(
            f"/api/v1/specialities/{spec.id}/status",
            json={"is_active": True},
            headers=headers
        )
        assert res_re.status_code == 200
        spec.refresh_from_db()
        assert spec.is_active is True


@pytest.mark.asyncio
async def test_set_speciality_status_security(auth_tokens, setup_models):
    """Non-admin requests to toggle speciality status are rejected."""
    transport = ASGITransport(app=app)
    spec = setup_models["spec"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.patch(
            f"/api/v1/specialities/{spec.id}/status",
            json={"is_active": False},
            headers={"Authorization": f"Bearer {auth_tokens['doctor']}"}
        )
        assert res.status_code == 403


# =============================================================================
# 5. POST /api/v1/doctors/{id}/department
# =============================================================================

@pytest.mark.asyncio
async def test_assign_doctor_department_admin_success(auth_tokens, setup_models):
    """Admin can assign or reassign a doctor's department."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doctor = setup_models["doctor"]
    dept = setup_models["dept"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post(
            f"/api/v1/doctors/{doctor.id}/department",
            json={"department_id": dept.id},
            headers=headers
        )
        assert res.status_code == 200
        doctor.refresh_from_db()
        assert doctor.department_id == dept.id


@pytest.mark.asyncio
async def test_assign_doctor_department_rejects_inactive(auth_tokens, setup_models):
    """Assigning doctor to an inactive department must be rejected with 400."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doctor = setup_models["doctor"]
    inactive_dept = setup_models["inactive_dept"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post(
            f"/api/v1/doctors/{doctor.id}/department",
            json={"department_id": inactive_dept.id},
            headers=headers
        )
        assert res.status_code == 400


@pytest.mark.asyncio
async def test_assign_doctor_department_security(auth_tokens, setup_models):
    """Non-admin and anonymous requests to assign doctor department are rejected."""
    transport = ASGITransport(app=app)
    doctor = setup_models["doctor"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res_anon = await client.post(f"/api/v1/doctors/{doctor.id}/department", json={"department_id": None})
        assert res_anon.status_code == 401

        res_doc = await client.post(
            f"/api/v1/doctors/{doctor.id}/department",
            json={"department_id": None},
            headers={"Authorization": f"Bearer {auth_tokens['doctor']}"}
        )
        assert res_doc.status_code == 403


# =============================================================================
# 6. POST /api/v1/doctors/{id}/specialities
# =============================================================================

@pytest.mark.asyncio
async def test_assign_doctor_specialities_admin_success(auth_tokens, setup_models):
    """Admin can map specialities to a doctor and set primary speciality."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doctor = setup_models["doctor"]
    spec = setup_models["spec"]

    payload = {
        "speciality_ids": [spec.id],
        "primary_speciality_id": spec.id
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post(
            f"/api/v1/doctors/{doctor.id}/specialities",
            json=payload,
            headers=headers
        )
        assert res.status_code == 200
        mapping = DoctorSpeciality.objects.filter(doctor=doctor, speciality=spec).first()
        assert mapping is not None
        assert mapping.is_primary is True


@pytest.mark.asyncio
async def test_assign_doctor_specialities_rejects_inactive(auth_tokens, setup_models):
    """Assigning inactive speciality to doctor is rejected with 400."""
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {auth_tokens['admin']}"}
    doctor = setup_models["doctor"]
    inactive_spec = setup_models["inactive_spec"]

    payload = {
        "speciality_ids": [inactive_spec.id]
    }

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post(
            f"/api/v1/doctors/{doctor.id}/specialities",
            json=payload,
            headers=headers
        )
        assert res.status_code == 400


@pytest.mark.asyncio
async def test_assign_doctor_specialities_security(auth_tokens, setup_models):
    """Non-admin and anonymous requests to assign doctor specialities are rejected."""
    transport = ASGITransport(app=app)
    doctor = setup_models["doctor"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res_anon = await client.post(f"/api/v1/doctors/{doctor.id}/specialities", json={"speciality_ids": []})
        assert res_anon.status_code == 401

        res_pat = await client.post(
            f"/api/v1/doctors/{doctor.id}/specialities",
            json={"speciality_ids": []},
            headers={"Authorization": f"Bearer {auth_tokens['patient']}"}
        )
        assert res_pat.status_code == 403
