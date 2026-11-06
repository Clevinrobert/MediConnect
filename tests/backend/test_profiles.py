"""
Phase 2 Unit, Integration, and RBAC Tests:
Departments, Specialities, Doctor Search, and User Profiles (Patient, Doctor, Receptionist).
"""

import pytest
from httpx import AsyncClient, ASGITransport
from django.test import Client as DjangoTestClient
from django.contrib.auth import get_user_model
from fastapi_app.main import app
from shared.services.auth_service import AuthService
from shared.services.department_service import DepartmentService
from shared.services.profile_service import ProfileService

User = get_user_model()


@pytest.fixture
def auth_tokens():
    """Generates valid bearer tokens for standard seed users across roles."""
    tokens = {}
    for username in ["admin", "dr_smith", "patient_john", "receptionist_mary"]:
        user = User.objects.filter(username=username).first()
        if user:
            roles = [r.role_name for r in user.roles.all()]
            tokens[username] = AuthService.generate_token(user_id=user.id, username=user.username, roles=roles)
    return tokens


@pytest.mark.asyncio
async def test_departments_and_specialities_list_public():
    """Verify that clinical departments and specialities are accessible via public REST endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. List departments
        res_dept = await client.get("/api/v1/departments")
        assert res_dept.status_code == 200
        dept_data = res_dept.json()
        assert isinstance(dept_data, list)
        assert len(dept_data) >= 1
        dept_codes = [d["code"] for d in dept_data]
        assert "CARDIO" in dept_codes

        # 2. List specialities
        res_spec = await client.get("/api/v1/specialities")
        assert res_spec.status_code == 200
        spec_data = res_spec.json()
        assert isinstance(spec_data, list)
        assert len(spec_data) >= 1
        spec_codes = [s["code"] for s in spec_data]
        assert "CARDIO_INT" in spec_codes


@pytest.mark.asyncio
async def test_admin_can_create_department_and_speciality(auth_tokens):
    """Verify that an Administrator can create new clinical departments and specialities."""
    import uuid
    from apps.core.models import Department, Speciality

    admin_token = auth_tokens.get("admin")
    assert admin_token is not None

    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {admin_token}"}
    suffix = uuid.uuid4().hex[:6].upper()
    dept_code = f"DERM_{suffix}"
    spec_code = f"DPED_{suffix}"

    dept_id = None
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Create department
            dept_payload = {
                "name": f"Dermatology Unit {suffix}",
                "code": dept_code,
                "description": "Skin and dermatological conditions care."
            }
            res_create_dept = await client.post("/api/v1/departments", json=dept_payload, headers=headers)
            assert res_create_dept.status_code == 201
            created_dept = res_create_dept.json()
            assert created_dept["code"] == dept_code
            dept_id = created_dept["id"]

            # Create speciality under this department
            spec_payload = {
                "name": f"Pediatric Dermatology {suffix}",
                "code": spec_code,
                "department_id": dept_id,
                "description": "Skin conditions in infants and adolescents."
            }
            res_create_spec = await client.post("/api/v1/specialities", json=spec_payload, headers=headers)
            assert res_create_spec.status_code == 201
            created_spec = res_create_spec.json()
            assert created_spec["code"] == spec_code
    finally:
        if dept_id:
            from asgiref.sync import sync_to_async
            await sync_to_async(lambda: Department.objects.filter(id=dept_id).delete())()


@pytest.mark.asyncio
async def test_non_admin_cannot_create_department(auth_tokens):
    """Negative authorization: Patients and Doctors cannot create departments."""
    patient_token = auth_tokens.get("patient_john")
    doctor_token = auth_tokens.get("dr_smith")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        dept_payload = {"name": "Unauthorized Dept", "code": "UNAUTH_D"}

        # 1. Unauthenticated request -> 401
        res_anon = await client.post("/api/v1/departments", json=dept_payload)
        assert res_anon.status_code == 401

        # 2. Patient request -> 403 Forbidden
        res_patient = await client.post(
            "/api/v1/departments",
            json=dept_payload,
            headers={"Authorization": f"Bearer {patient_token}"}
        )
        assert res_patient.status_code == 403

        # 3. Doctor request -> 403 Forbidden
        res_doctor = await client.post(
            "/api/v1/departments",
            json=dept_payload,
            headers={"Authorization": f"Bearer {doctor_token}"}
        )
        assert res_doctor.status_code == 403


@pytest.mark.asyncio
async def test_doctor_directory_search_and_filtering():
    """Verify doctor directory filtering by keyword, department, and telehealth."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Search all active doctors
        res = await client.get("/api/v1/doctors")
        assert res.status_code == 200
        docs = res.json()
        assert len(docs) >= 1

        # Search specifically for dr_smith
        res_search = await client.get("/api/v1/doctors?q=dr_smith")
        assert res_search.status_code == 200
        found = res_search.json()
        assert any(d["username"] == "dr_smith" for d in found)

        # Filter by telehealth
        res_tele = await client.get("/api/v1/doctors?telehealth_only=true")
        assert res_tele.status_code == 200
        tele_docs = res_tele.json()
        for d in tele_docs:
            assert d["is_available_for_telehealth"] is True


@pytest.mark.asyncio
async def test_patient_profile_lifecycle(auth_tokens):
    """Verify that a patient can retrieve and update their own demographics and medical history."""
    patient_token = auth_tokens.get("patient_john")
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {patient_token}"}

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Get current profile
        res_get = await client.get("/api/v1/patients/me", headers=headers)
        assert res_get.status_code == 200
        profile = res_get.json()
        assert profile["username"] == "patient_john"

        # 2. Update profile
        update_data = {
            "blood_group": "AB+",
            "emergency_contact_name": "Mary Jane",
            "emergency_contact_phone": "+1-555-8899",
            "address": "456 Healthcare Blvd, Suite 2",
            "medical_history_summary": "Asthma treated with albuterol inhaler. No penicillin allergy."
        }
        res_put = await client.put("/api/v1/patients/me", json=update_data, headers=headers)
        assert res_put.status_code == 200
        updated = res_put.json()
        assert updated["blood_group"] == "AB+"
        assert updated["emergency_contact_name"] == "Mary Jane"
        assert "Asthma" in updated["medical_history_summary"]

        # 3. Confirm persistence
        res_verify = await client.get("/api/v1/patients/me", headers=headers)
        assert res_verify.json()["blood_group"] == "AB+"


@pytest.mark.asyncio
async def test_doctor_profile_lifecycle(auth_tokens):
    """Verify that a doctor can view and update their clinical bio and consultation fee."""
    doctor_token = auth_tokens.get("dr_smith")
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {doctor_token}"}

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Read doctor profile
        res_get = await client.get("/api/v1/doctors/me", headers=headers)
        assert res_get.status_code == 200
        doc = res_get.json()
        assert doc["username"] == "dr_smith"

        # 2. Update fee and bio
        update_payload = {
            "consultation_fee": 150.00,
            "bio": "Updated clinical bio: Senior Cardiologist with focus on preventive and lifestyle cardiology.",
            "is_available_for_telehealth": True,
        }
        res_put = await client.put("/api/v1/doctors/me", json=update_payload, headers=headers)
        assert res_put.status_code == 200
        updated_doc = res_put.json()
        assert updated_doc["consultation_fee"] == 150.00
        assert "preventive and lifestyle" in updated_doc["bio"]


def test_django_portal_profile_access_control():
    """Verify Django views enforce role-based access control for profiles and department management."""
    client = DjangoTestClient()

    patient_user = User.objects.get(username="patient_john")
    doctor_user = User.objects.get(username="dr_smith")
    receptionist_user = User.objects.get(username="receptionist_mary")
    admin_user = User.objects.get(username="admin")

    # 1. Patient accessing Patient Profile -> 200 OK
    client.force_login(patient_user)
    res_pat_prof = client.get("/patient/profile/")
    assert res_pat_prof.status_code == 200
    assert "Patient Health Profile" in res_pat_prof.content.decode("utf-8")

    # 2. Patient accessing Doctor Profile -> Denied / Redirected (302)
    res_pat_doc = client.get("/doctor/profile/")
    assert res_pat_doc.status_code == 302

    # 3. Patient accessing Admin Departments -> Denied / Redirected (302)
    res_pat_dept = client.get("/admin/departments/")
    assert res_pat_dept.status_code == 302

    # 4. Doctor accessing Doctor Profile -> 200 OK
    client.force_login(doctor_user)
    res_doc_prof = client.get("/doctor/profile/")
    assert res_doc_prof.status_code == 200
    assert "Doctor Credentials & Profile" in res_doc_prof.content.decode("utf-8")

    # 5. Doctor accessing Patient Profile -> Denied / Redirected (302)
    res_doc_pat = client.get("/patient/profile/")
    assert res_doc_pat.status_code == 302

    # 6. Receptionist accessing Receptionist Profile -> 200 OK
    client.force_login(receptionist_user)
    res_rec_prof = client.get("/receptionist/profile/")
    assert res_rec_prof.status_code == 200
    assert "Front-Desk Staff Profile" in res_rec_prof.content.decode("utf-8")

    # 7. Admin accessing Admin Departments -> 200 OK
    client.force_login(admin_user)
    res_adm_dept = client.get("/admin/departments/")
    assert res_adm_dept.status_code == 200
    assert "Hospital Clinical Departments" in res_adm_dept.content.decode("utf-8")

    # 8. All authenticated roles can browse Doctors Directory -> 200 OK
    client.force_login(patient_user)
    res_dir = client.get("/doctors/")
    assert res_dir.status_code == 200
    assert "Hospital Medical Directory" in res_dir.content.decode("utf-8")
