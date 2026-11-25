"""
Pytest configuration, fixtures, and isolated test harness for Clinical Service.
Guarantees NO live production or dev MySQL connections during tests.
Uses SQLite in-memory database with StaticPool for fast, isolated test execution.
"""

import os
import sys
from pathlib import Path
from datetime import date, time, datetime, timezone
from typing import Generator, Dict, Any, List
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure services/clinical-service is in sys.path
SERVICE_DIR = Path(__file__).resolve().parent.parent
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

# Enforce isolated test environment variables before importing app modules
os.environ["USE_SQLITE_FALLBACK"] = "True"
os.environ["SQLITE_DB_PATH"] = ":memory:"
os.environ["SERVICE_PORT"] = "8004"
os.environ["ENVIRONMENT"] = "testing"
os.environ["DJANGO_SECRET_KEY"] = "test-clinical-service-secret-key-2026-isolated"
os.environ["DEBUG"] = "False"

from app.core.config import settings
from app.db.session import Base, get_db
from app.models import (
    Consultation,
    ConsultationAmendment,
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
    ClinicalAuditLog,
    User,
    DoctorProfile,
    PatientProfile,
    Appointment,
)
from app.main import app

import hmac
import hashlib
import base64
import json
import time as time_module

# Isolated in-memory SQLite engine with StaticPool and Foreign Key enforcement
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


def create_test_token(
    user_id: int = 1,
    username: str = "doctor_smith",
    roles: List[str] = None,
    expires_in: int = 3600,
    secret_key: str = None,
) -> str:
    """Helper to generate signed HMAC-SHA256 Identity Service tokens for tests."""
    roles = roles or ["DOCTOR"]
    key = (secret_key or settings.SECRET_KEY).encode("utf-8")
    payload = {
        "sub": str(user_id),
        "username": username,
        "roles": roles,
        "exp": int(time_module.time()) + expires_in,
    }
    raw_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
    sig = hmac.new(key, b64_payload.encode("ascii"), hashlib.sha256).digest()
    b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{b64_payload}.{b64_sig}"


@pytest.fixture(scope="function")
def db_session() -> Generator:
    """Provides a fresh isolated database session per test function."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session) -> Generator[TestClient, None, None]:
    """Test client with lifespan management and overridden get_db dependency."""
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
def seed_data(db_session) -> Dict[str, Any]:
    """Seeds authoritative baseline entities for clinical testing."""
    # 1. Doctors
    u_doc1 = User(id=1, username="dr_sarah", email="sarah@mediconnect.local", is_active=True)
    doc1 = DoctorProfile(id=1, user_id=1, license_number="MED-12345", consultation_fee=100.00, is_active=True)
    
    u_doc2 = User(id=5, username="dr_other", email="other@mediconnect.local", is_active=True)
    doc2 = DoctorProfile(id=2, user_id=5, license_number="MED-99999", consultation_fee=150.00, is_active=True)

    # 2. Patients
    u_pat1 = User(id=2, username="john_patient", email="john@example.com", is_active=True)
    pat1 = PatientProfile(id=1, user_id=2, gender="MALE", blood_group="O+", emergency_contact_phone="+1234567890")

    u_pat2 = User(id=6, username="jane_patient", email="jane@example.com", is_active=True)
    pat2 = PatientProfile(id=2, user_id=6, gender="FEMALE", blood_group="A+", emergency_contact_phone="+1987654321")

    # 3. Staff & Admin
    u_rec = User(id=3, username="receptionist_bob", email="bob@mediconnect.local", is_active=True)
    u_adm = User(id=4, username="admin_super", email="admin@mediconnect.local", is_active=True)

    # 4. Appointments
    apt1 = Appointment(
        id=101,
        patient_id=1,
        doctor_id=1,
        appointment_date=date.today(),
        start_time=time(9, 0),
        end_time=time(9, 30),
        status="CONFIRMED",
        reason_for_visit="Migraine headache and light sensitivity",
    )
    apt_cancelled = Appointment(
        id=102,
        patient_id=1,
        doctor_id=1,
        appointment_date=date.today(),
        start_time=time(10, 0),
        end_time=time(10, 30),
        status="CANCELLED",
        reason_for_visit="Routine physical exam",
    )
    apt_other = Appointment(
        id=103,
        patient_id=2,
        doctor_id=2,
        appointment_date=date.today(),
        start_time=time(11, 0),
        end_time=time(11, 30),
        status="CONFIRMED",
        reason_for_visit="Severe skin rash on arms",
    )

    db_session.add_all([
        u_doc1, doc1,
        u_doc2, doc2,
        u_pat1, pat1,
        u_pat2, pat2,
        u_rec, u_adm,
        apt1, apt_cancelled, apt_other
    ])
    db_session.commit()

    return {
        "doctor_user": u_doc1,
        "doctor_profile": doc1,
        "other_doctor_user": u_doc2,
        "other_doctor_profile": doc2,
        "patient_user": u_pat1,
        "patient_profile": pat1,
        "other_patient_user": u_pat2,
        "other_patient_profile": pat2,
        "receptionist_user": u_rec,
        "admin_user": u_adm,
        "appointment": apt1,
        "cancelled_appointment": apt_cancelled,
        "other_appointment": apt_other,
    }


@pytest.fixture
def doctor_headers() -> Dict[str, str]:
    token = create_test_token(user_id=1, username="dr_sarah", roles=["DOCTOR"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def other_doctor_headers() -> Dict[str, str]:
    token = create_test_token(user_id=5, username="dr_other", roles=["DOCTOR"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def patient_headers() -> Dict[str, str]:
    token = create_test_token(user_id=2, username="john_patient", roles=["PATIENT"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def other_patient_headers() -> Dict[str, str]:
    token = create_test_token(user_id=6, username="jane_patient", roles=["PATIENT"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def receptionist_headers() -> Dict[str, str]:
    token = create_test_token(user_id=3, username="receptionist_bob", roles=["RECEPTIONIST"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers() -> Dict[str, str]:
    token = create_test_token(user_id=4, username="admin_super", roles=["ADMIN"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def mock_appointment_service(monkeypatch, db_session):
    """
    Mock AppointmentServiceClient inter-service HTTP calls for isolated test execution.
    Simulates Appointment Service internal machine-to-machine API.
    """
    from app.services.appointment_client import appointment_client

    def fake_get_appointment(appointment_id: int):
        apt = db_session.get(Appointment, appointment_id)
        if not apt:
            return None
        doc_user_id = apt.doctor.user_id if getattr(apt, "doctor", None) and getattr(apt.doctor, "user", None) else apt.doctor_id
        return {
            "id": apt.id,
            "patient_id": apt.patient_id,
            "doctor_id": apt.doctor_id,
            "doctor_user_id": doc_user_id,
            "status": apt.status,
            "reason_for_visit": apt.reason_for_visit or "",
            "appointment_date": str(apt.appointment_date),
            "start_time": str(apt.start_time),
            "end_time": str(apt.end_time),
        }

    def fake_sync_clinical_status(appointment_id: int, status: str, doctor_id: int, consultation_id: int):
        apt = db_session.get(Appointment, appointment_id)
        if apt:
            apt.status = status
            db_session.flush()
        return {
            "synced": True,
            "status_code": 200,
            "appointment_id": appointment_id,
            "status": status,
            "error": None,
        }

    monkeypatch.setattr(appointment_client, "get_appointment", fake_get_appointment)
    monkeypatch.setattr(appointment_client, "sync_clinical_status", fake_sync_clinical_status)

