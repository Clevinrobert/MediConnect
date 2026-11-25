"""Pytest fixtures for Billing Service with isolated in-memory SQLite database."""

import os
import sys
import time
from typing import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

# Ensure service directory is on python path
service_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if service_root not in sys.path:
    sys.path.insert(0, service_root)

from app.db.session import Base, get_db
from app.main import app
from app.core.config import settings
from app.core.security import create_token
from app.providers.mock_payment_provider import MockPaymentProvider

# Test SQLite Engine
TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    MockPaymentProvider.clear_test_cache()
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        MockPaymentProvider.clear_test_cache()


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_token(user_id: int = 1, role: str = "patient", expired: bool = False) -> str:
    now = int(time.time())
    exp = now - 3600 if expired else now + 3600
    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "role": role,
        "exp": exp,
    }
    return create_token(payload)


@pytest.fixture
def patient_headers():
    return {"Authorization": f"Bearer {make_token(user_id=25, role='patient')}"}


@pytest.fixture
def other_patient_headers():
    return {"Authorization": f"Bearer {make_token(user_id=99, role='patient')}"}


@pytest.fixture
def doctor_headers():
    return {"Authorization": f"Bearer {make_token(user_id=10, role='doctor')}"}


@pytest.fixture
def admin_headers():
    return {"Authorization": f"Bearer {make_token(user_id=1, role='admin')}"}
