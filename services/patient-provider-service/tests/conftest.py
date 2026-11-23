"""
Pytest Test Harness & Fixtures for Patient & Provider Service
Uses isolated file-based SQLite database in temp directory.
Guarantees zero connections or modifications to live production MySQL.
"""

import os
import sys
import tempfile
import time
import base64
import hmac
import hashlib
import json
from pathlib import Path
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

# Ensure services/patient-provider-service is on sys.path
SERVICE_DIR = Path(__file__).resolve().parent.parent
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

# Force isolated SQLite testing mode
os.environ["USE_SQLITE_FALLBACK"] = "True"
TEST_DB_PATH = os.path.join(tempfile.gettempdir(), "mediconnect_provider_test.sqlite3")
os.environ["SQLITE_DB_PATH"] = TEST_DB_PATH

from src.database import engine, Base, SessionLocal
from src.main import app
from src.models import (
    Department,
    Speciality,
    PatientProfile,
    DoctorProfile,
    DoctorSpeciality,
    ReceptionistProfile,
    AdminProfile,
)
from src.config import settings


def generate_test_token(user_id: int, username: str, roles: list[str]) -> str:
    """Generates valid transitional HMAC-SHA256 token matching contract."""
    key = settings.SECRET_KEY.encode("utf-8")
    payload = {
        "sub": str(user_id),
        "username": username,
        "roles": roles,
        "exp": int(time.time()) + 86400,
    }
    raw_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
    sig = hmac.new(key, b64_payload.encode("ascii"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b64_payload}.{b64_sig}"


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Initializes schema once per test session."""
    if os.path.exists(TEST_DB_PATH):
        try:
            os.remove(TEST_DB_PATH)
        except OSError:
            pass

    Base.metadata.create_all(bind=engine)
    yield
    try:
        engine.dispose()
        if os.path.exists(TEST_DB_PATH):
            os.remove(TEST_DB_PATH)
    except OSError:
        pass


@pytest.fixture(autouse=True)
def clean_database():
    """Cleans tables before each test run for total isolation."""
    session = SessionLocal()
    try:
        session.query(DoctorSpeciality).delete()
        # Null out head_of_department_id to prevent circular FK constraint errors
        session.query(Department).update({"head_of_department_id": None})
        session.commit()
        session.query(DoctorProfile).delete()
        session.query(Speciality).delete()
        session.query(Department).delete()
        session.query(PatientProfile).delete()
        session.query(ReceptionistProfile).delete()
        session.query(AdminProfile).delete()
        session.commit()
    finally:
        session.close()
    yield


@pytest.fixture
def client():
    """FastAPI TestClient fixture."""
    return TestClient(app)


@pytest.fixture
def db_session():
    """Direct database session fixture."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def admin_headers():
    token = generate_test_token(user_id=1, username="admin_super", roles=["ADMIN"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def doctor_headers():
    token = generate_test_token(user_id=101, username="dr_house", roles=["DOCTOR"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def patient_headers():
    token = generate_test_token(user_id=202, username="john_doe", roles=["PATIENT"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def receptionist_headers():
    token = generate_test_token(user_id=303, username="front_desk", roles=["RECEPTIONIST"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_department(db_session):
    """Pre-seeds a sample active clinical department."""
    dept = Department(
        name="Cardiology",
        code="CARD",
        description="Cardiac clinical care",
        is_active=True
    )
    db_session.add(dept)
    db_session.commit()
    db_session.refresh(dept)
    return dept


@pytest.fixture
def sample_speciality(db_session, sample_department):
    """Pre-seeds a sample active speciality under sample_department."""
    spec = Speciality(
        name="Interventional Cardiology",
        code="INT-CARD",
        department_id=sample_department.id,
        description="Cardiac catheterization and stenting",
        is_active=True
    )
    db_session.add(spec)
    db_session.commit()
    db_session.refresh(spec)
    return spec
