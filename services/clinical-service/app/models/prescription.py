"""
SQLAlchemy 2.0 ORM Mappings for Electronic Prescriptions, Items, and Documents.
Matches Django core.models.Prescription, PrescriptionItem, and PrescriptionDocument.
Migration Origin: 0004_add_clinical_consultations_prescriptions_audit.py
"""

import uuid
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
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.external import PK_BIGINT


class PrescriptionStatusEnum(str, Enum):
    """Canonical prescription statuses."""
    DRAFT = "DRAFT"
    ISSUED = "ISSUED"
    CANCELLED = "CANCELLED"


class Prescription(Base):
    """
    Electronic medical prescription issued by a Doctor during a Consultation.
    Lifecycle: DRAFT -> ISSUED -> CANCELLED.
    Table: prescriptions
    """
    __tablename__ = "prescriptions"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    consultation_id = Column(
        BigInteger,
        ForeignKey("consultations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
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
    prescription_number = Column(String(64), unique=True, nullable=False, index=True)
    status = Column(
        String(20),
        default=PrescriptionStatusEnum.DRAFT.value,
        nullable=False,
        index=True,
    )
    clinical_notes = Column(Text, default="", nullable=True)
    issued_at = Column(DateTime, nullable=True)
    cancellation_reason = Column(Text, default="", nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancelled_by_id = Column(
        BigInteger,
        nullable=True,
        index=True,
    )
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    # Intra-service relationships only
    consultation = relationship("Consultation", back_populates="prescriptions")
    items = relationship("PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan")
    document = relationship("PrescriptionDocument", back_populates="prescription", uselist=False, cascade="all, delete-orphan")

    # Authoritative Composite Indexes from Migration 0004
    __table_args__ = (
        Index("prescriptio_patient_e097dd_idx", "patient_id", "status"),
        Index("prescriptio_doctor__104814_idx", "doctor_id", "status"),
        Index("prescriptio_consult_5c1696_idx", "consultation_id", "status"),
    )


class PrescriptionItem(Base):
    """
    Individual medication item prescribed as part of an electronic prescription.
    Table: prescription_items
    """
    __tablename__ = "prescription_items"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    prescription_id = Column(
        BigInteger,
        ForeignKey("prescriptions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    medication_name = Column(String(200), nullable=False, index=True)
    strength = Column(String(100), default="", nullable=False)
    dosage = Column(String(100), nullable=False)
    route = Column(String(50), default="Oral", nullable=False)
    frequency = Column(String(100), nullable=False)
    duration = Column(String(100), nullable=False)
    quantity = Column(String(50), nullable=False)
    instructions = Column(Text, default="", nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # Relationships
    prescription = relationship("Prescription", back_populates="items")


class PrescriptionDocument(Base):
    """
    Generated PDF document metadata and protected filesystem storage tracking.
    One-to-one relationship with Prescription.
    Table: prescription_documents
    """
    __tablename__ = "prescription_documents"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    prescription_id = Column(
        BigInteger,
        ForeignKey("prescriptions.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    document_uuid = Column(
        String(36),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: str(uuid.uuid4()),
    )
    file_path = Column(String(500), nullable=False)
    file_checksum_sha256 = Column(String(64), nullable=False)
    file_size_bytes = Column(BigInteger, default=0, nullable=False)
    generated_at = Column(DateTime, server_default=func.now(), nullable=False)
    generated_by_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    prescription = relationship("Prescription", back_populates="document")
    generated_by = relationship("User")

