"""
Phase 5B Dedicated Automated Tests: Hospital Department & Speciality Management
Tests administrative department lifecycle, medical specialities, doctor affiliations,
relationship integrity, status toggling, deletion safety, and RBAC security.
"""

import uuid
import pytest
from backend.fastapi_app.main import app
from django.test import Client
from apps.accounts.models import User
from apps.core.models import (
    Department,
    Speciality,
    DoctorProfile,
    DoctorSpeciality,
    Appointment,
    Consultation,
    Prescription,
)
from shared.permissions.rbac import RoleEnum
from shared.services.department_service import DepartmentService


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


# =============================================================================
# 1. RBAC & Security Access Control Tests
# =============================================================================

def test_unauthenticated_user_redirected_from_admin_departments(auth_client):
    """Anonymous requests to /admin/departments/ must redirect to login with next parameter."""
    res_get = auth_client.get("/admin/departments/")
    assert res_get.status_code == 302
    assert "/login/?next=/admin/departments/" in res_get["Location"]

    res_post = auth_client.post("/admin/departments/", {"action": "create_department", "name": "Hack", "code": "HACK"})
    assert res_post.status_code == 302
    assert "/login/?next=/admin/departments/" in res_post["Location"]


def test_patient_cannot_access_admin_departments(auth_client, test_users):
    """Patients attempting to access department management must be redirected to patient dashboard."""
    auth_client.force_login(test_users["patient"])
    res_get = auth_client.get("/admin/departments/")
    assert res_get.status_code == 302
    assert res_get["Location"] == "/patient/dashboard/"

    res_post = auth_client.post("/admin/departments/", {"action": "create_department", "name": "Bad", "code": "BAD"})
    assert res_post.status_code == 302
    assert res_post["Location"] == "/patient/dashboard/"


def test_doctor_cannot_access_admin_departments(auth_client, test_users):
    """Doctors attempting to access administrative department management must be redirected to doctor dashboard."""
    auth_client.force_login(test_users["doctor"])
    res_get = auth_client.get("/admin/departments/")
    assert res_get.status_code == 302
    assert res_get["Location"] == "/doctor/dashboard/"

    res_post = auth_client.post("/admin/departments/", {"action": "create_department", "name": "Bad", "code": "BAD"})
    assert res_post.status_code == 302
    assert res_post["Location"] == "/doctor/dashboard/"


def test_receptionist_cannot_access_admin_departments(auth_client, test_users):
    """Receptionists attempting to access department management must be redirected to receptionist dashboard."""
    auth_client.force_login(test_users["receptionist"])
    res_get = auth_client.get("/admin/departments/")
    assert res_get.status_code == 302
    assert res_get["Location"] == "/receptionist/dashboard/"


def test_admin_can_access_admin_departments_page(auth_client, test_users):
    """Hospital Administrator must successfully access /admin/departments/ with HTTP 200."""
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/admin/departments/")
    assert res.status_code == 200
    content = res.content.decode("utf-8")
    assert "Hospital Clinical Departments" in content
    assert "Clinical Departments" in content
    assert "Medical Specialities" in content
    assert "Doctor Affiliations" in content


# =============================================================================
# 2. Department Lifecycle Management Tests
# =============================================================================

def test_admin_can_create_department_via_portal(auth_client, test_users):
    """Admin can create a new department with code, name, and description."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6].upper()
    dept_name = f"Test Unit {suffix}"
    dept_code = f"TU_{suffix}"

    res = auth_client.post("/admin/departments/", {
        "action": "create_department",
        "name": dept_name,
        "code": dept_code,
        "description": "Experimental clinical test unit.",
        "is_active": "on",
        "current_tab": "departments",
    })
    assert res.status_code == 302

    dept = Department.objects.filter(code=dept_code).first()
    assert dept is not None
    assert dept.name == dept_name
    assert dept.is_active is True
    assert dept.description == "Experimental clinical test unit."


def test_department_duplicate_validation(auth_client, test_users):
    """Duplicate department name or code must be rejected with an informative error."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6].upper()
    dept_name = f"Duplicate Unit {suffix}"
    dept_code = f"DUP_{suffix}"

    # First creation succeeds
    DepartmentService.create_department(name=dept_name, code=dept_code, description="First")

    # Second creation with same name
    res_same_name = auth_client.post("/admin/departments/", {
        "action": "create_department",
        "name": dept_name,
        "code": f"DIFF_{suffix}",
    }, follow=True)
    content = res_same_name.content.decode("utf-8")
    assert f"A department with name &#x27;{dept_name}&#x27; already exists." in content or f"A department with name '{dept_name}' already exists." in content

    # Second creation with same code
    res_same_code = auth_client.post("/admin/departments/", {
        "action": "create_department",
        "name": f"Different Name {suffix}",
        "code": dept_code,
    }, follow=True)
    content2 = res_same_code.content.decode("utf-8")
    assert f"A department with code &#x27;{dept_code}&#x27; already exists." in content2 or f"A department with code '{dept_code}' already exists." in content2


def test_admin_can_edit_department(auth_client, test_users):
    """Admin can update department details and assign Head of Department."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(name=f"Edit Me {suffix}", code=f"EM_{suffix}")
    doctor_prof = DoctorProfile.objects.filter(user=test_users["doctor"]).first()

    res = auth_client.post("/admin/departments/", {
        "action": "edit_department",
        "department_id": dept.id,
        "name": f"Edited Unit {suffix}",
        "code": f"EM_{suffix}",  # Keeping own code is valid
        "description": "Updated description",
        "head_of_department_id": str(doctor_prof.id) if doctor_prof else "",
        "is_active": "on",
    })
    assert res.status_code == 302

    dept.refresh_from_db()
    assert dept.name == f"Edited Unit {suffix}"
    assert dept.description == "Updated description"
    if doctor_prof:
        assert dept.head_of_department_id == doctor_prof.id


def test_admin_can_toggle_department_status(auth_client, test_users):
    """Admin can deactivate and reactivate a department without deleting it."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(name=f"Toggle Dept {suffix}", code=f"TD_{suffix}", is_active=True)

    # Deactivate
    res_deact = auth_client.post("/admin/departments/", {
        "action": "toggle_department_status",
        "department_id": dept.id,
        "target_status": "false",
    })
    assert res_deact.status_code == 302
    dept.refresh_from_db()
    assert dept.is_active is False

    # Reactivate
    res_act = auth_client.post("/admin/departments/", {
        "action": "toggle_department_status",
        "department_id": dept.id,
        "target_status": "true",
    })
    assert res_act.status_code == 302
    dept.refresh_from_db()
    assert dept.is_active is True


def test_department_deactivation_preserves_historical_records(auth_client, test_users):
    """Deactivating a department never deletes linked doctor profiles, specialities, or appointments."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(name=f"History Dept {suffix}", code=f"HD_{suffix}", is_active=True)
    spec = Speciality.objects.create(name=f"History Spec {suffix}", code=f"HS_{suffix}", department=dept)

    # Deactivate department
    DepartmentService.set_department_status(dept.id, False)

    dept.refresh_from_db()
    assert dept.is_active is False
    # Speciality record remains intact in database
    assert Speciality.objects.filter(id=spec.id).exists()
    assert Speciality.objects.get(id=spec.id).department_id == dept.id


# =============================================================================
# 3. Speciality Lifecycle Management Tests
# =============================================================================

def test_admin_can_create_speciality(auth_client, test_users):
    """Admin can create a medical speciality linked to an active department."""
    auth_client.force_login(test_users["admin"])
    dept = Department.objects.filter(is_active=True).first()
    assert dept is not None

    suffix = uuid.uuid4().hex[:6].upper()
    spec_name = f"Spec Test {suffix}"
    spec_code = f"ST_{suffix}"

    res = auth_client.post("/admin/departments/", {
        "action": "create_speciality",
        "name": spec_name,
        "code": spec_code,
        "department_id": dept.id,
        "description": "Diagnostic and therapeutic sub-speciality.",
        "is_active": "on",
    })
    assert res.status_code == 302

    spec = Speciality.objects.filter(code=spec_code).first()
    assert spec is not None
    assert spec.name == spec_name
    assert spec.department_id == dept.id
    assert spec.is_active is True


def test_speciality_creation_rejects_inactive_department(auth_client, test_users):
    """Cannot attach a new speciality to an inactive department."""
    auth_client.force_login(test_users["admin"])
    suffix = uuid.uuid4().hex[:6].upper()
    inactive_dept = Department.objects.create(name=f"Inactive Dept {suffix}", code=f"IN_{suffix}", is_active=False)

    res = auth_client.post("/admin/departments/", {
        "action": "create_speciality",
        "name": f"Spec Under Inactive {suffix}",
        "code": f"SUI_{suffix}",
        "department_id": inactive_dept.id,
    }, follow=True)

    content = res.content.decode("utf-8")
    assert "Cannot associate speciality with inactive department" in content
    assert not Speciality.objects.filter(code=f"SUI_{suffix}").exists()


def test_speciality_duplicate_validation(auth_client, test_users):
    """Duplicate speciality name or code must be rejected."""
    auth_client.force_login(test_users["admin"])
    dept = Department.objects.filter(is_active=True).first()
    suffix = uuid.uuid4().hex[:6].upper()
    spec_name = f"Spec Dup {suffix}"
    spec_code = f"SD_{suffix}"

    DepartmentService.create_speciality(name=spec_name, code=spec_code, department_id=dept.id)

    # Re-post same name
    res = auth_client.post("/admin/departments/", {
        "action": "create_speciality",
        "name": spec_name,
        "code": f"OTHER_{suffix}",
        "department_id": dept.id,
    }, follow=True)
    content = res.content.decode("utf-8")
    assert f"A speciality with name &#x27;{spec_name}&#x27; already exists." in content or f"A speciality with name '{spec_name}' already exists." in content


def test_admin_can_edit_speciality(auth_client, test_users):
    """Admin can edit an existing speciality and update its parent department."""
    auth_client.force_login(test_users["admin"])
    dept = Department.objects.filter(is_active=True).first()
    suffix = uuid.uuid4().hex[:6].upper()
    spec = Speciality.objects.create(name=f"Original Spec {suffix}", code=f"OS_{suffix}", department=dept)

    res = auth_client.post("/admin/departments/", {
        "action": "edit_speciality",
        "speciality_id": spec.id,
        "name": f"Renamed Spec {suffix}",
        "code": f"OS_{suffix}",
        "department_id": dept.id,
        "description": "Updated speciality description.",
        "is_active": "on",
    })
    assert res.status_code == 302

    spec.refresh_from_db()
    assert spec.name == f"Renamed Spec {suffix}"
    assert spec.description == "Updated speciality description."


def test_admin_can_toggle_speciality_status(auth_client, test_users):
    """Admin can deactivate and activate a speciality without data loss."""
    auth_client.force_login(test_users["admin"])
    dept = Department.objects.filter(is_active=True).first()
    suffix = uuid.uuid4().hex[:6].upper()
    spec = Speciality.objects.create(name=f"Toggle Spec {suffix}", code=f"TS_{suffix}", department=dept, is_active=True)

    # Deactivate
    res_deact = auth_client.post("/admin/departments/", {
        "action": "toggle_speciality_status",
        "speciality_id": spec.id,
        "target_status": "false",
    })
    assert res_deact.status_code == 302
    spec.refresh_from_db()
    assert spec.is_active is False

    # Reactivate
    res_act = auth_client.post("/admin/departments/", {
        "action": "toggle_speciality_status",
        "speciality_id": spec.id,
        "target_status": "true",
    })
    assert res_act.status_code == 302
    spec.refresh_from_db()
    assert spec.is_active is True


# =============================================================================
# 4. Doctor Department & Speciality Affiliation Tests
# =============================================================================

def test_admin_can_assign_doctor_department(auth_client, test_users):
    """Admin can assign a doctor to an active clinical department."""
    auth_client.force_login(test_users["admin"])
    doctor = DoctorProfile.objects.filter(user=test_users["doctor"]).first()
    assert doctor is not None

    suffix = uuid.uuid4().hex[:6].upper()
    dept = Department.objects.create(name=f"Assign Dept {suffix}", code=f"AD_{suffix}", is_active=True)
    orig_dept_id = doctor.department_id

    try:
        res = auth_client.post("/admin/departments/", {
            "action": "assign_doctor_department",
            "doctor_id": doctor.id,
            "department_id": str(dept.id),
        })
        assert res.status_code == 302

        doctor.refresh_from_db()
        assert doctor.department_id == dept.id
    finally:
        # Restore doctor's original department and remove test department
        doctor.department_id = orig_dept_id
        doctor.save(update_fields=["department_id"])
        dept.delete()


def test_doctor_department_assignment_rejects_inactive_department(auth_client, test_users):
    """Assigning a doctor to an inactive department must be rejected."""
    auth_client.force_login(test_users["admin"])
    doctor = DoctorProfile.objects.filter(user=test_users["doctor"]).first()
    suffix = uuid.uuid4().hex[:6].upper()
    inactive_dept = Department.objects.create(name=f"Inactive Dept {suffix}", code=f"ID_{suffix}", is_active=False)

    try:
        res = auth_client.post("/admin/departments/", {
            "action": "assign_doctor_department",
            "doctor_id": doctor.id,
            "department_id": str(inactive_dept.id),
        }, follow=True)

        content = res.content.decode("utf-8")
        assert "Cannot assign doctor to inactive department" in content
    finally:
        inactive_dept.delete()


def test_admin_can_assign_doctor_specialities(auth_client, test_users):
    """Admin can map active specialities to a doctor and designate a primary speciality."""
    auth_client.force_login(test_users["admin"])
    doctor = DoctorProfile.objects.filter(user=test_users["doctor"]).first()
    dept = Department.objects.filter(is_active=True).first()
    suffix = uuid.uuid4().hex[:6].upper()
    spec1 = Speciality.objects.create(name=f"Doctor Spec 1 {suffix}", code=f"DS1_{suffix}", department=dept, is_active=True)
    spec2 = Speciality.objects.create(name=f"Doctor Spec 2 {suffix}", code=f"DS2_{suffix}", department=dept, is_active=True)

    orig_specs = list(DoctorSpeciality.objects.filter(doctor=doctor).values("speciality_id", "is_primary"))

    try:
        res = auth_client.post("/admin/departments/", {
            "action": "assign_doctor_specialities",
            "doctor_id": doctor.id,
            "speciality_ids": [str(spec1.id), str(spec2.id)],
            "primary_speciality_id": str(spec2.id),
        })
        assert res.status_code == 302

        mappings = list(DoctorSpeciality.objects.filter(doctor=doctor, speciality_id__in=[spec1.id, spec2.id]))
        assert len(mappings) == 2
        spec2_mapping = next(m for m in mappings if m.speciality_id == spec2.id)
        assert spec2_mapping.is_primary is True
    finally:
        # Restore doctor's original specialities and remove test specialities
        DoctorSpeciality.objects.filter(doctor=doctor).delete()
        for s in orig_specs:
            DoctorSpeciality.objects.create(doctor=doctor, speciality_id=s["speciality_id"], is_primary=s["is_primary"])
        spec1.delete()
        spec2.delete()


def test_doctor_specialities_assignment_rejects_inactive_speciality(auth_client, test_users):
    """Assigning an inactive speciality to a doctor must be rejected."""
    auth_client.force_login(test_users["admin"])
    doctor = DoctorProfile.objects.filter(user=test_users["doctor"]).first()
    dept = Department.objects.filter(is_active=True).first()
    suffix = uuid.uuid4().hex[:6].upper()
    inactive_spec = Speciality.objects.create(name=f"Inactive Spec {suffix}", code=f"IS_{suffix}", department=dept, is_active=False)

    try:
        res = auth_client.post("/admin/departments/", {
            "action": "assign_doctor_specialities",
            "doctor_id": doctor.id,
            "speciality_ids": [str(inactive_spec.id)],
        }, follow=True)

        content = res.content.decode("utf-8")
        assert "Cannot assign inactive speciality" in content
    finally:
        inactive_spec.delete()


# =============================================================================
# 5. Clinical Confidentiality Separation Verification
# =============================================================================

def test_department_portal_does_not_expose_clinical_records(auth_client, test_users):
    """
    Administrator department and speciality management must not expose
    clinical consultation notes, private intake reasons, or electronic prescriptions.
    """
    auth_client.force_login(test_users["admin"])
    res = auth_client.get("/admin/departments/")
    assert res.status_code == 200

    content = res.content.decode("utf-8")
    # Must not contain clinical workspace elements or fields
    assert "chief_complaint" not in content
    assert "physical_exam" not in content
    assert "prescription_items" not in content
    assert "digital_signature" not in content
