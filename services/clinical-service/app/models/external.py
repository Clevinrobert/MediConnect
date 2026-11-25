"""
Read-Only Auxiliary Table Mappings for External Cross-Service Dependencies.
Preserves foreign key navigation and join relationships in the shared MySQL database
WITHOUT claiming ownership or modifying external services.

Tables owned externally:
- users (owned by Identity Service)
- patient_profiles (owned by Patient & Provider Service)
- doctor_profiles (owned by Patient & Provider Service)
- appointments (owned by Appointment Service)
"""

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    Date,
    Time,
    DateTime,
    Boolean,
    Numeric,
    ForeignKey,
)
from sqlalchemy.orm import relationship
from app.db.session import Base

# Cross-engine primary key compatibility (SQLite requires Integer for autoincrement)
PK_BIGINT = BigInteger().with_variant(Integer, "sqlite")


class User(Base):
    """Read-only view of users table (owned by Identity Service)."""
    __tablename__ = "users"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    username = Column(String(150), unique=True, nullable=False, index=True)
    email = Column(String(254), unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)


class DoctorProfile(Base):
    """Read-only view of doctor_profiles table (owned by Patient & Provider Service)."""
    __tablename__ = "doctor_profiles"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    license_number = Column(String(50), unique=True, nullable=False)
    consultation_fee = Column(Numeric(10, 2), default=0.00, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    user = relationship("User")


class PatientProfile(Base):
    """Read-only view of patient_profiles table (owned by Patient & Provider Service)."""
    __tablename__ = "patient_profiles"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    gender = Column(String(10), default="", nullable=False)
    blood_group = Column(String(5), default="", nullable=False)
    emergency_contact_phone = Column(String(20), default="", nullable=False)

    user = relationship("User")


class Appointment(Base):
    """Read-only view of appointments table (owned by Appointment Service)."""
    __tablename__ = "appointments"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    patient_id = Column(BigInteger, ForeignKey("patient_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    appointment_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    status = Column(String(20), default="CONFIRMED", nullable=False, index=True)
    reason_for_visit = Column(Text, nullable=True)

    patient = relationship("PatientProfile")
    doctor = relationship("DoctorProfile")

