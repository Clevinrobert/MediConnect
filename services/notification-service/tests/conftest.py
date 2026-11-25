"""
Pytest configuration and test harness for Notification Service.
Guarantees NO live production or dev MySQL connections during tests.
Uses SQLite in-memory database with StaticPool for fast, isolated test execution.
"""

import os
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Generator, Dict, Any
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import hmac
import hashlib
import base64
import json
import time as time_module

# Ensure services/notification-service is in sys.path
SERVICE_DIR = Path(__file__).resolve().parent.parent
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

# Enforce isolated test environment variables
os.environ["USE_SQLITE_FALLBACK"] = "True"
os.environ["SQLITE_DB_PATH"] = ":memory:"
os.environ["SERVICE_PORT"] = "8005"
os.environ["ENVIRONMENT"] = "testing"
os.environ["DJANGO_SECRET_KEY"] = "test-notification-service-secret-key-2026-isolated"
os.environ["INTERNAL_SERVICE_KEY"] = "test-internal-service-key-2026"
os.environ["WORKER_ENABLED"] = "False"
os.environ["DEBUG"] = "False"

from app.core.config import settings
from app.db.session import Base, get_db
from app.models import (
    User,
    Notification,
    NotificationPreference,
    NotificationTemplate,
    NotificationDeliveryAttempt,
    DeliveryStatusEnum,
)
from app.main import app

# Isolated in-memory SQLite engine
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


TestingSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=test_engine
)


def create_test_token(user_id: int, role: str, email: str, secret: str = None, exp_offset: int = 3600) -> str:
    """Generate a signed HMAC-SHA256 JWT matching Identity Service tokens."""
    key = (secret or settings.DJANGO_SECRET_KEY).encode("utf-8")
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "user_id": user_id,
        "sub": str(user_id),
        "email": email,
        "role": role,
        "exp": int(time_module.time()) + exp_offset,
        "iat": int(time_module.time()),
    }

    def b64url(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    hdr_b64 = b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    msg = f"{hdr_b64}.{payload_b64}".encode("utf-8")
    sig = hmac.new(key, msg, hashlib.sha256).digest()
    sig_b64 = b64url(sig)

    return f"{hdr_b64}.{payload_b64}.{sig_b64}"


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Create all tables in memory once for the test session."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session() -> Generator:
    """Provide a transactional database session clean for each test."""
    session = TestingSessionLocal()
    try:
        # Seed test users if missing
        if not session.get(User, 1):
            session.add_all([
                User(id=1, username="patient_jane", email="jane@example.com", phone_number="+15550001", is_active=True),
                User(id=2, username="doctor_john", email="john@example.com", phone_number="+15550002", is_active=True),
                User(id=99, username="admin_super", email="admin@example.com", phone_number="+15550099", is_active=True),
            ])
            session.commit()

        # Clean mutable tables between test executions
        session.query(NotificationDeliveryAttempt).delete()
        session.query(NotificationPreference).delete()
        from app.models.consumed_event import ConsumedEvent
        session.query(ConsumedEvent).delete()
        session.query(Notification).delete()
        session.commit()

        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(db_session) -> Generator[TestClient, None, None]:
    """TestClient with get_db overridden to use testing session."""
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def patient_token() -> str:
    return create_test_token(user_id=1, role="patient", email="jane@example.com")


@pytest.fixture
def doctor_token() -> str:
    return create_test_token(user_id=2, role="doctor", email="john@example.com")


@pytest.fixture
def admin_token() -> str:
    return create_test_token(user_id=99, role="admin", email="admin@example.com")


@pytest.fixture
def patient_headers(patient_token) -> Dict[str, str]:
    return {"Authorization": f"Bearer {patient_token}"}


@pytest.fixture
def doctor_headers(doctor_token) -> Dict[str, str]:
    return {"Authorization": f"Bearer {doctor_token}"}


@pytest.fixture
def admin_headers(admin_token) -> Dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def internal_headers() -> Dict[str, str]:
    return {"X-Internal-Service-Key": settings.INTERNAL_SERVICE_KEY}
