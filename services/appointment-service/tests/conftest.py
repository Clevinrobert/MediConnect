"""
Pytest Test Fixtures for Appointment Service
Provides in-memory SQLite isolated test environment with cross-engine foreign key support,
pre-seeded hospital departments, doctors, schedules, breaks, patients, and role tokens.
"""

import os
import sys
from pathlib import Path
from datetime import date, time, datetime, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure services/appointment-service is on sys.path
SERVICE_DIR = Path(__file__).resolve().parent.parent
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

# Force isolated SQLite test mode
os.environ["USE_SQLITE_FALLBACK"] = "True"
os.environ["DEBUG"] = "False"
os.environ["DJANGO_SECRET_KEY"] = "test-secret-key-for-appointment-service-2026"

from src.config import settings
from src.database import Base, get_db
from src.models import (
    User,
    Department,
    Speciality,
    DoctorProfile,
    DoctorSpeciality,
    PatientProfile,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Appointment,
    Consultation,
    ClinicalAuditLog
)
from src.security import TokenVerifier, RoleEnum
from src.main import app

# Create in-memory SQLite engine with foreign key enforcement
TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(test_engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def generate_test_token(user_id: int, username: str, roles: list) -> str:
    """Generates valid HMAC-SHA256 bearer token for testing."""
    import hmac
    import hashlib
    import base64
    import json
    import time

    payload = {
        "id": user_id,
        "user_id": user_id,
        "username": username,
        "roles": roles,
        "exp": int(time.time()) + 3600,
    }
    json_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(json_bytes).decode("utf-8").rstrip("=")

    key = settings.SECRET_KEY.encode("utf-8")
    sig = hmac.new(key, b64_payload.encode("utf-8"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("utf-8").rstrip("=")

    return f"{b64_payload}.{b64_sig}"


@pytest.fixture(scope="function")
def db_session():
    """Provides a pristine SQLite database session per test function."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session):
    """FastAPI TestClient with overridden get_db dependency."""
    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def seed_data(db_session):
    """
    Pre-populates database with standard hospital test entities:
    - Active Department ("Cardiology")
    - Inactive Department ("Neurology")
    - Active Doctor with working shifts, break, holiday, and unavailable period
    - Inactive Department Doctor
    - Patient 1 ("patient_john")
    - Patient 2 ("patient_jane")
    - Receptionist ("receptionist_mary")
    - Administrator ("admin_boss")
    """
    # 1. Departments
    dept_active = Department(name="Cardiology", code="CARD", is_active=True)
    dept_inactive = Department(name="Neurology", code="NEUR", is_active=False)
    db_session.add_all([dept_active, dept_inactive])
    db_session.flush()

    # 2. Specialities
    spec_cardio = Speciality(name="Interventional Cardiology", code="ICARD", department_id=dept_active.id, is_active=True)
    db_session.add(spec_cardio)
    db_session.flush()

    # 3. Users
    u_doc = User(username="dr_smith", email="dr_smith@test.org", is_active=True)
    u_doc_inact = User(username="dr_inactive_dept", email="dr_inact@test.org", is_active=True)
    u_pat1 = User(username="patient_john", email="john@test.org", is_active=True)
    u_pat2 = User(username="patient_jane", email="jane@test.org", is_active=True)
    u_rec = User(username="receptionist_mary", email="mary@test.org", is_active=True)
    u_admin = User(username="admin_boss", email="admin@test.org", is_active=True)
    db_session.add_all([u_doc, u_doc_inact, u_pat1, u_pat2, u_rec, u_admin])
    db_session.flush()

    # 4. Profiles
    doc_active = DoctorProfile(
        user_id=u_doc.id,
        department_id=dept_active.id,
        license_number="LIC-SMITH-001",
        consultation_fee=150.00,
        is_active=True,
        is_available_for_telehealth=True
    )
    doc_inact_dept = DoctorProfile(
        user_id=u_doc_inact.id,
        department_id=dept_inactive.id,
        license_number="LIC-INACT-002",
        consultation_fee=120.00,
        is_active=True,
        is_available_for_telehealth=False
    )
    pat1 = PatientProfile(
        user_id=u_pat1.id,
        gender="M",
        blood_group="O+",
        emergency_contact_phone="+1-555-0101"
    )
    pat2 = PatientProfile(
        user_id=u_pat2.id,
        gender="F",
        blood_group="A-",
        emergency_contact_phone="+1-555-0202"
    )
    db_session.add_all([doc_active, doc_inact_dept, pat1, pat2])
    db_session.flush()

    # Link doctor speciality
    doc_spec = DoctorSpeciality(doctor_id=doc_active.id, speciality_id=spec_cardio.id, is_primary=True)
    db_session.add(doc_spec)

    # 5. Schedules, Breaks, Holidays for doc_active
    tomorrow = date.today() + timedelta(days=1)
    tomorrow_weekday = tomorrow.weekday()

    # Working shift tomorrow: 09:00 - 17:00, 30m slots
    sched = DoctorSchedule(
        doctor_id=doc_active.id,
        weekday=tomorrow_weekday,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration_minutes=30,
        is_active=True
    )
    # Break tomorrow: 13:00 - 14:00 (Lunch)
    brk = DoctorBreak(
        doctor_id=doc_active.id,
        weekday=tomorrow_weekday,
        start_time=time(13, 0),
        end_time=time(14, 0),
        description="Lunch Break",
        is_active=True
    )
    # Holiday: 7 days in future
    future_holiday_date = date.today() + timedelta(days=7)
    hol = DoctorHoliday(
        doctor_id=doc_active.id,
        holiday_date=future_holiday_date,
        description="Cardiology Conference"
    )
    # Unavailable period: 3 days in future 14:00 - 16:00
    future_unavail_date = date.today() + timedelta(days=3)
    unavail = DoctorUnavailablePeriod(
        doctor_id=doc_active.id,
        start_datetime=datetime.combine(future_unavail_date, time(14, 0)),
        end_datetime=datetime.combine(future_unavail_date, time(16, 0)),
        reason="Grand Rounds Lecture",
        created_by_id=u_admin.id
    )
    db_session.add_all([sched, brk, hol, unavail])
    db_session.commit()

    # Tokens
    tokens = {
        "doctor": generate_test_token(u_doc.id, u_doc.username, [RoleEnum.DOCTOR.value]),
        "patient1": generate_test_token(u_pat1.id, u_pat1.username, [RoleEnum.PATIENT.value]),
        "patient2": generate_test_token(u_pat2.id, u_pat2.username, [RoleEnum.PATIENT.value]),
        "receptionist": generate_test_token(u_rec.id, u_rec.username, [RoleEnum.RECEPTIONIST.value]),
        "admin": generate_test_token(u_admin.id, u_admin.username, [RoleEnum.ADMIN.value]),
    }

    return {
        "doctor": doc_active,
        "doctor_inactive_dept": doc_inact_dept,
        "patient1": pat1,
        "patient2": pat2,
        "department_active": dept_active,
        "department_inactive": dept_inactive,
        "tomorrow": tomorrow,
        "future_holiday_date": future_holiday_date,
        "future_unavail_date": future_unavail_date,
        "tokens": tokens,
    }
