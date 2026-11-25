"""
External cross-service entity views for Telehealth Service.
Read-only references without claiming table ownership.
"""

from sqlalchemy import Column, Integer, BigInteger, String, Boolean
from app.db.session import Base

PK_BIGINT = BigInteger().with_variant(Integer, "sqlite")


class User(Base):
    """Read-only view of users table (owned by Identity Service)."""
    __tablename__ = "users"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    username = Column(String(150), unique=True, nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Appointment(Base):
    """Read-only view of appointments table (owned by Appointment Service)."""
    __tablename__ = "appointments"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    patient_id = Column(BigInteger, nullable=False)
    doctor_id = Column(BigInteger, nullable=False)
    status = Column(String(20), nullable=False)

