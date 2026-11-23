"""
SQLAlchemy 2.0 Database Models for Appointment Service
Provides byte-for-byte schema parity with authoritative MySQL DDL and Django migrations.
Owns:
  - doctor_schedules
  - doctor_breaks
  - doctor_holidays
  - doctor_unavailable_periods
  - appointments
Provides read-only auxiliary models for transitional navigation of cross-service references.
"""

from datetime import datetime, date, time
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    SmallInteger,
    String,
    Text,
    Date,
    Time,
    DateTime,
    Boolean,
    ForeignKey,
    Index,
    UniqueConstraint,
    Numeric,
    func
)
from sqlalchemy.orm import relationship
from .database import Base

# Cross-Engine Primary Key: SQLite requires Integer for autoincrement primary keys; MySQL uses BigInteger
PK_BIGINT = BigInteger().with_variant(Integer, "sqlite")


# =============================================================================
# Read-Only Auxiliary Models (Transitional Shared-Database Navigation)
# =============================================================================

class User(Base):
    """Read-only view of users table (owned by Identity Service)."""
    __tablename__ = "users"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    username = Column(String(150), unique=True, nullable=False, index=True)
    email = Column(String(254), unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)


class Department(Base):
    """Read-only view of departments table (owned by Patient & Provider Service)."""
    __tablename__ = "departments"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Speciality(Base):
    """Read-only view of specialities table (owned by Patient & Provider Service)."""
    __tablename__ = "specialities"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    department_id = Column(BigInteger, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    department = relationship("Department")


class DoctorProfile(Base):
    """Read-only view of doctor_profiles table (owned by Patient & Provider Service)."""
    __tablename__ = "doctor_profiles"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department_id = Column(BigInteger, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    license_number = Column(String(50), unique=True, nullable=False)
    consultation_fee = Column(Numeric(10, 2), default=0.00, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_available_for_telehealth = Column(Boolean, default=False, nullable=False)

    user = relationship("User")
    department = relationship("Department")
    specialities = relationship("DoctorSpeciality", back_populates="doctor")


class DoctorSpeciality(Base):
    """Read-only view of doctor_specialities table (owned by Patient & Provider Service)."""
    __tablename__ = "doctor_specialities"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False)
    speciality_id = Column(BigInteger, ForeignKey("specialities.id", ondelete="CASCADE"), nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)

    doctor = relationship("DoctorProfile", back_populates="specialities")
    speciality = relationship("Speciality")


class PatientProfile(Base):
    """Read-only view of patient_profiles table (owned by Patient & Provider Service)."""
    __tablename__ = "patient_profiles"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    gender = Column(String(10), default="", nullable=False)
    blood_group = Column(String(5), default="", nullable=False)
    emergency_contact_phone = Column(String(20), default="", nullable=False)

    user = relationship("User")


class Consultation(Base):
    """Read-only view of consultations table (owned by Clinical Service)."""
    __tablename__ = "consultations"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    appointment_id = Column(BigInteger, ForeignKey("appointments.id", ondelete="RESTRICT"), unique=True, nullable=False)
    status = Column(String(20), default="IN_PROGRESS", nullable=False)


class ClinicalAuditLog(Base):
    """Read-only view of clinical audit logs."""
    __tablename__ = "clinical_audit_logs"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    actor_id = Column(BigInteger, nullable=True)
    actor_username = Column(String(150), default="anonymous", nullable=False)
    actor_role = Column(String(50), default="UNKNOWN", nullable=False)
    action = Column(String(64), nullable=False)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(128), nullable=False)
    patient_id = Column(BigInteger, nullable=True)
    ip_address = Column(String(45), nullable=True)
    outcome = Column(String(20), default="SUCCESS", nullable=False)
    metadata_json = Column(Text, default="{}", nullable=False)
    timestamp = Column(DateTime(timezone=True), default=func.now(), nullable=False)


# =============================================================================
# Authoritatively Owned Models (Appointment Service)
# =============================================================================

class DoctorSchedule(Base):
    """
    Working schedule shifts for doctors.
    Defines recurring weekly shifts, slot durations, and effective date boundaries.
    """
    __tablename__ = "doctor_schedules"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    weekday = Column(SmallInteger, nullable=False, index=True)  # 0=Monday, 6=Sunday
    start_time = Column(Time, nullable=False, index=True)
    end_time = Column(Time, nullable=False, index=True)
    slot_duration_minutes = Column(Integer, default=30, nullable=False)
    effective_from = Column(Date, nullable=True)
    effective_until = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    doctor = relationship("DoctorProfile")

    __table_args__ = (
        Index("idx_doc_sched_lookup", "doctor_id", "weekday", "is_active"),
        Index("idx_doc_sched_weekday", "weekday"),
        Index("idx_doc_sched_times", "start_time", "end_time"),
    )


class DoctorBreak(Base):
    """
    Scheduled breaks during a doctor's working hours (e.g., daily lunch 12:30-13:30).
    Weekday=NULL applies to all active working days.
    """
    __tablename__ = "doctor_breaks"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    weekday = Column(SmallInteger, nullable=True, index=True)  # NULL applies to all active days, or 0-6
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    description = Column(String(100), default="Lunch Break", nullable=False)
    effective_from = Column(Date, nullable=True)
    effective_until = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    doctor = relationship("DoctorProfile")

    __table_args__ = (
        Index("idx_doc_breaks_lookup", "doctor_id", "is_active"),
        Index("idx_doc_breaks_weekday", "weekday"),
    )


class DoctorHoliday(Base):
    """
    Full-day calendar closures or annual leave for doctors or hospital-wide facilities.
    """
    __tablename__ = "doctor_holidays"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False)
    holiday_date = Column(Date, nullable=False, index=True)
    description = Column(String(255), default="Annual Leave / Public Holiday", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    doctor = relationship("DoctorProfile")

    __table_args__ = (
        UniqueConstraint("doctor_id", "holiday_date", name="uniq_doctor_holiday"),
        Index("idx_doc_holidays_date", "holiday_date"),
    )


class DoctorUnavailablePeriod(Base):
    """
    Arbitrary date-time interval blocks when a doctor is unavailable (e.g. conference, emergency surgery).
    """
    __tablename__ = "doctor_unavailable_periods"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False)
    start_datetime = Column(DateTime(timezone=True), nullable=False, index=True)
    end_datetime = Column(DateTime(timezone=True), nullable=False, index=True)
    reason = Column(String(255), default="", nullable=False)
    created_by_id = Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    doctor = relationship("DoctorProfile")
    created_by = relationship("User")

    __table_args__ = (
        Index("idx_doc_unavail_range", "doctor_id", "start_datetime", "end_datetime"),
    )


class Appointment(Base):
    """
    Clinical appointment between a verified Patient and Doctor.
    Status state machine: PENDING, CONFIRMED, IN_PROGRESS, COMPLETED, CANCELLED, NO_SHOW.
    """
    __tablename__ = "appointments"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    patient_id = Column(BigInteger, ForeignKey("patient_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    doctor_id = Column(BigInteger, ForeignKey("doctor_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    appointment_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False, index=True)
    end_time = Column(Time, nullable=False, index=True)
    appointment_type = Column(String(20), default="IN_PERSON", nullable=False, index=True)
    status = Column(String(20), default="CONFIRMED", nullable=False, index=True)
    reason_for_visit = Column(Text, default="", nullable=False)
    cancellation_reason = Column(Text, default="", nullable=False)
    cancelled_by_id = Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    created_by_id = Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    patient = relationship("PatientProfile")
    doctor = relationship("DoctorProfile")
    cancelled_by = relationship("User", foreign_keys=[cancelled_by_id])
    created_by = relationship("User", foreign_keys=[created_by_id])
    consultation = relationship("Consultation", uselist=False)

    __table_args__ = (
        Index("idx_appointments_doc_date_stat", "doctor_id", "appointment_date", "status"),
        Index("idx_appointments_patient_stat", "patient_id", "status"),
        Index("idx_appointments_date_stat", "appointment_date", "status"),
        Index("idx_appointments_times", "start_time", "end_time"),
    )
