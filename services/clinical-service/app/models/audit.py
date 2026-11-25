"""
SQLAlchemy 2.0 ORM Mapping for Append-Only Clinical Audit Logs.
Matches Django core.models.ClinicalAuditLog with exact schema parity.
Migration Origin:
- 0004_add_clinical_consultations_prescriptions_audit.py (Table & Columns)
- 0005_add_clinical_audit_triggers.py (Append-only database triggers)

CRITICAL INVARIANTS:
1. actor_id and patient_id are logical ID fields (BigInteger), NOT physical foreign keys.
2. Updates and deletes are strictly prohibited at the application layer via ORM event listeners.
3. Database engine level triggers trg_clinical_audit_no_update and trg_clinical_audit_no_delete
   enforce append-only immutability.
"""

from enum import Enum
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    DateTime,
    JSON,
    Index,
    func,
    event,
)
from app.db.session import Base
from app.models.external import PK_BIGINT


class ClinicalAuditActionEnum(str, Enum):
    """Canonical clinical audit action identifiers."""
    CONSULTATION_START = "CONSULTATION_START"
    CONSULTATION_UPDATE = "CONSULTATION_UPDATE"
    CONSULTATION_COMPLETE = "CONSULTATION_COMPLETE"
    CONSULTATION_AMENDMENT = "CONSULTATION_AMENDMENT"
    CONSULTATION_READ = "CONSULTATION_READ"
    PATIENT_HISTORY_READ = "PATIENT_HISTORY_READ"
    PRESCRIPTION_CREATE = "PRESCRIPTION_CREATE"
    PRESCRIPTION_UPDATE = "PRESCRIPTION_UPDATE"
    PRESCRIPTION_ISSUE = "PRESCRIPTION_ISSUE"
    PRESCRIPTION_CANCEL = "PRESCRIPTION_CANCEL"
    PRESCRIPTION_READ = "PRESCRIPTION_READ"
    PRESCRIPTION_PDF_GENERATED = "PRESCRIPTION_PDF_GENERATED"
    PRESCRIPTION_DOCUMENT_ACCESS_DENIED = "PRESCRIPTION_DOCUMENT_ACCESS_DENIED"
    PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED = "PRESCRIPTION_DOCUMENT_INTEGRITY_FAILED"


class ClinicalAuditLog(Base):
    """
    Append-only clinical audit log recording all access, modifications, and document generations.
    Table: clinical_audit_logs
    """
    __tablename__ = "clinical_audit_logs"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    # Logical IDs without foreign keys (preserves historical logs upon patient/user lifecycle changes)
    actor_id = Column(BigInteger, nullable=True, index=True)
    actor_username = Column(String(150), default="", nullable=False)
    actor_role = Column(String(50), default="", nullable=False)
    action = Column(String(64), nullable=False, index=True)
    resource_type = Column(String(64), nullable=False, index=True)
    resource_id = Column(String(128), nullable=False)
    patient_id = Column(BigInteger, nullable=True, index=True)
    ip_address = Column(String(39), nullable=True)
    timestamp = Column(DateTime, server_default=func.now(), nullable=False, index=True)
    outcome = Column(String(20), default="SUCCESS", nullable=False, index=True)
    metadata_ = Column("metadata", JSON, default=dict, nullable=False)

    # Authoritative Composite Indexes from Migration 0004
    __table_args__ = (
        Index("clinical_au_resourc_5786af_idx", "resource_type", "resource_id"),
        Index("clinical_au_actor_i_9cbffb_idx", "actor_id", "action"),
        Index("clinical_au_patient_f405e4_idx", "patient_id", "timestamp"),
    )


# =============================================================================
# Application-Level Append-Only Invariant Enforcement
# =============================================================================

@event.listens_for(ClinicalAuditLog, "before_update", propagate=True)
def prevent_clinical_audit_update(mapper, connection, target):
    """Prevents update mutations on ClinicalAuditLog instances."""
    raise PermissionError("ClinicalAuditLog records are append-only and cannot be updated.")


@event.listens_for(ClinicalAuditLog, "before_delete", propagate=True)
def prevent_clinical_audit_delete(mapper, connection, target):
    """Prevents delete mutations on ClinicalAuditLog instances."""
    raise PermissionError("ClinicalAuditLog records are append-only and cannot be deleted.")

