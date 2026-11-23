"""
Pytest Configuration & Fixtures for Identity Service
Configures isolated in-memory SQLite database harness.
Guarantees NO interactions with or modifications to live production MySQL.
"""

import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Ensure services/identity-service is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Force SQLite in-memory mode for isolated testing
os.environ["USE_SQLITE_FALLBACK"] = "True"
os.environ["DJANGO_SETTINGS_MODULE"] = "src.db_settings"

from src.database import init_django
init_django()

from django.core.management import call_command
from django.db import connection

from src.main import app
from src.models import User, Role, UserRole
from src.security import SecurityService
from src.rbac import RoleEnum


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Sets up the isolated SQLite schema once per test session."""
    import tempfile
    os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
    test_db = os.path.join(tempfile.gettempdir(), "mediconnect_identity_test.sqlite3")
    if os.path.exists(test_db):
        try:
            os.remove(test_db)
        except OSError:
            pass

    call_command("migrate", run_syncdb=True, verbosity=0)

    # Pre-seed canonical hospital roles
    for role_name in RoleEnum.all_roles():
        Role.objects.get_or_create(
            role_name=role_name,
            defaults={"description": f"Canonical role: {role_name}"}
        )

    yield

    # Clean up test database file on session exit
    try:
        connection.close()
        if os.path.exists(test_db):
            os.remove(test_db)
    except OSError:
        pass

    # Teardown: connection automatically discarded on process exit


@pytest.fixture(autouse=True)
def clean_db():
    """Ensures each test has a clean state while retaining canonical roles."""
    UserRole.objects.all().delete()
    User.objects.all().delete()
    for role_name in RoleEnum.all_roles():
        Role.objects.get_or_create(
            role_name=role_name,
            defaults={"description": f"Canonical role: {role_name}"}
        )
    yield


@pytest.fixture
def client():
    """FastAPI TestClient fixture."""
    return TestClient(app)


@pytest.fixture
def admin_user():
    """Seeds an active ADMIN user and returns user dict with valid token."""
    hashed_pw = SecurityService.hash_password("AdminPass123!")
    user = User.objects.create(
        username="admin_test",
        email="admin@mediconnect.com",
        password=hashed_pw,
        is_active=True,
        is_verified=True,
        is_staff=True,
    )
    admin_role = Role.objects.get(role_name=RoleEnum.ADMIN.value)
    UserRole.objects.create(user=user, role=admin_role)

    token = SecurityService.generate_token(
        user_id=user.id,
        username=user.username,
        roles=[RoleEnum.ADMIN.value]
    )
    return {
        "user": user,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"}
    }


@pytest.fixture
def patient_user():
    """Seeds an active PATIENT user and returns user dict with valid token."""
    hashed_pw = SecurityService.hash_password("PatientPass123!")
    user = User.objects.create(
        username="patient_test",
        email="patient@mediconnect.com",
        password=hashed_pw,
        phone="+15551112233",
        is_active=True,
        is_verified=True,
    )
    patient_role = Role.objects.get(role_name=RoleEnum.PATIENT.value)
    UserRole.objects.create(user=user, role=patient_role)

    token = SecurityService.generate_token(
        user_id=user.id,
        username=user.username,
        roles=[RoleEnum.PATIENT.value]
    )
    return {
        "user": user,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"}
    }


@pytest.fixture
def doctor_user():
    """Seeds an active DOCTOR user and returns user dict with valid token."""
    hashed_pw = SecurityService.hash_password("DoctorPass123!")
    user = User.objects.create(
        username="doctor_test",
        email="doctor@mediconnect.com",
        password=hashed_pw,
        phone="+15552223344",
        is_active=True,
        is_verified=True,
    )
    doctor_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    UserRole.objects.create(user=user, role=doctor_role)

    token = SecurityService.generate_token(
        user_id=user.id,
        username=user.username,
        roles=[RoleEnum.DOCTOR.value]
    )
    return {
        "user": user,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"}
    }
