"""
SQLAlchemy 2.0 ORM Mappings for Consultations and Amendments.
Matches Django core.models.Consultation and core.models.ConsultationAmendment with exact schema parity.
Migration Origin: 0004_add_clinical_consultations_prescriptions_audit.py
"""

from enum import Enum
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.orm import relationship, synonym
from app.db.session import Base
from app.models.external import PK_BIGINT


class ConsultationStatusEnum(str, Enum):
    """Canonical consultation statuses."""
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


class Consultation(Base):
    """
    Clinical consultation record for an appointment encounter.
    One-to-one logical relationship with appointment.
    Table: consultations
    """
    __tablename__ = "consultations"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    appointment_id = Column(
        BigInteger,
        unique=True,
        nullable=False,
    )
    patient_id = Column(
        BigInteger,
        nullable=False,
        index=True,
    )
    doctor_id = Column(
        BigInteger,
        nullable=False,
        index=True,
    )
    status = Column(
        String(20),
        default=ConsultationStatusEnum.IN_PROGRESS.value,
        nullable=False,
        index=True,
    )
    chief_complaint = Column(Text, default="", nullable=False)
    examination_notes = Column(Text, default="", nullable=True)
    diagnosis = Column(Text, default="", nullable=True)
    treatment_plan = Column(Text, default="", nullable=True)
    started_at = Column(DateTime, server_default=func.now(), nullable=False)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    # Intra-service relationships only
    amendments = relationship("ConsultationAmendment", back_populates="consultation", cascade="all, delete-orphan")
    prescriptions = relationship("Prescription", back_populates="consultation", cascade="all, delete-orphan")

    # Authoritative Composite Indexes from Migration 0004
    __table_args__ = (
        Index("consultatio_doctor__fd2d75_idx", "doctor_id", "status"),
        Index("consultatio_patient_45acff_idx", "patient_id", "status"),
        Index("consultatio_status_8d0655_idx", "status", "completed_at"),
    )


class ConsultationAmendment(Base):
    """
    Auditable addendum/revision to a completed consultation.
    Preserves original consultation notes from being silently overwritten.
    Table: consultation_amendments
    """
    __tablename__ = "consultation_amendments"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    consultation_id = Column(
        BigInteger,
        ForeignKey("consultations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amended_by_id = Column(
        BigInteger,
        nullable=True,
        index=True,
    )
    amendment_notes = Column(Text, nullable=False)
    amendment_note = synonym("amendment_notes")
    reason = Column(String(255), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # Intra-service relationship only
    consultation = relationship("Consultation", back_populates="amendments")

    # Authoritative Composite Index from Migration 0004
    __table_args__ = (
        Index("consultatio_consult_81bab5_idx", "consultation_id", "created_at"),
    )

