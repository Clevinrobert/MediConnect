"""
Patient & Provider Service Models
SQLAlchemy 2.0 Declarative Models strictly mapped to the 7 target tables:
1. departments
2. specialities
3. patient_profiles
4. doctor_profiles
5. doctor_specialities
6. receptionist_profiles
7. admin_profiles
"""

from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    BigInteger,
    String,
    Text,
    Boolean,
    Date,
    DateTime,
    Numeric,
    Integer,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


# Compatible primary key type: BigInteger in MySQL (matches Django BigAutoField), Integer in SQLite
PK_BIGINT = BigInteger().with_variant(Integer, "sqlite")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Department(Base):
    """Hospital clinical department (e.g. Cardiology, Neurology)."""
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    head_of_department_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"),
        nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    # Relationships
    specialities: Mapped[List["Speciality"]] = relationship(
        "Speciality", back_populates="department", cascade="all, delete-orphan"
    )
    doctors: Mapped[List["DoctorProfile"]] = relationship(
        "DoctorProfile",
        foreign_keys="DoctorProfile.department_id",
        back_populates="department"
    )
    head_of_department: Mapped[Optional["DoctorProfile"]] = relationship(
        "DoctorProfile",
        foreign_keys=[head_of_department_id],
        post_update=True
    )


class Speciality(Base):
    """Clinical speciality belonging to a department."""
    __tablename__ = "specialities"

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    # Relationships
    department: Mapped["Department"] = relationship("Department", back_populates="specialities")
    doctor_mappings: Mapped[List["DoctorSpeciality"]] = relationship(
        "DoctorSpeciality", back_populates="speciality", cascade="all, delete-orphan"
    )


class PatientProfile(Base):
    """
    Patient demographics and baseline medical info.
    One-to-one logical relationship with user_id owned by Identity Service.
    """
    __tablename__ = "patient_profiles"

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    blood_group: Mapped[str] = mapped_column(String(10), nullable=False, default="UNKNOWN")
    emergency_contact_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    emergency_contact_phone: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    medical_history_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )


class DoctorProfile(Base):
    """
    Doctor credentials, department affiliation, consultation fees, and clinical bio.
    One-to-one logical relationship with user_id owned by Identity Service.
    """
    __tablename__ = "doctor_profiles"

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    license_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    consultation_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    qualifications: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    years_of_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_available_for_telehealth: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    # Relationships
    department: Mapped[Optional["Department"]] = relationship(
        "Department",
        foreign_keys=[department_id],
        back_populates="doctors"
    )
    speciality_mappings: Mapped[List["DoctorSpeciality"]] = relationship(
        "DoctorSpeciality",
        back_populates="doctor",
        cascade="all, delete-orphan"
    )


class DoctorSpeciality(Base):
    """Intermediate mapping table between doctors and clinical specialities."""
    __tablename__ = "doctor_specialities"
    __table_args__ = (
        UniqueConstraint("doctor_id", "speciality_id", name="uniq_doctor_speciality"),
    )

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    doctor_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    speciality_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("specialities.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    # Relationships
    doctor: Mapped["DoctorProfile"] = relationship("DoctorProfile", back_populates="speciality_mappings")
    speciality: Mapped["Speciality"] = relationship("Speciality", back_populates="doctor_mappings")


class ReceptionistProfile(Base):
    """
    Front-desk staff profile for hospital receptionists.
    One-to-one logical relationship with user_id owned by Identity Service.
    """
    __tablename__ = "receptionist_profiles"

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    staff_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    desk_location: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    shift_details: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )


class AdminProfile(Base):
    """
    Hospital administrator profile for governance and institutional auditing.
    One-to-one logical relationship with user_id owned by Identity Service.
    """
    __tablename__ = "admin_profiles"

    id: Mapped[int] = mapped_column(PK_BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    employee_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    department_access: Mapped[str] = mapped_column(String(100), nullable=False, default="GLOBAL")
    office_location: Mapped[str] = mapped_column(String(150), nullable=False, default="Executive Suite 100")
    is_master_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )
