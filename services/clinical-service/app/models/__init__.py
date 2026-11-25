"""
Clinical Service Database Models Package.
Exports all 6 core clinical domain models and auxiliary external references.
"""

from app.models.external import (
    User,
    DoctorProfile,
    PatientProfile,
    Appointment,
)
from app.models.consultation import (
    Consultation,
    ConsultationAmendment,
    ConsultationStatusEnum,
)
from app.models.prescription import (
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
    PrescriptionStatusEnum,
)
from app.models.audit import (
    ClinicalAuditLog,
    ClinicalAuditActionEnum,
)
from app.models.outbox import (
    AppointmentStatusSyncOutbox,
    OutboxStatus,
)

__all__ = [
    # Core Clinical Domain Models (Owned by Clinical Service)
    "Consultation",
    "ConsultationAmendment",
    "Prescription",
    "PrescriptionItem",
    "PrescriptionDocument",
    "ClinicalAuditLog",
    "AppointmentStatusSyncOutbox",
    "OutboxStatus",
    # Enums
    "ConsultationStatusEnum",
    "PrescriptionStatusEnum",
    "ClinicalAuditActionEnum",
    # Read-Only Auxiliary Models (Cross-Service References)
    "User",
    "DoctorProfile",
    "PatientProfile",
    "Appointment",
]

