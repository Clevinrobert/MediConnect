"""
Repository package for Clinical Service.
Provides database access methods for consultations, prescriptions, documents, and audit logs.
"""

from .consultation_repository import ConsultationRepository
from .prescription_repository import PrescriptionRepository
from .document_repository import DocumentRepository
from .audit_repository import AuditRepository

__all__ = [
    "ConsultationRepository",
    "PrescriptionRepository",
    "DocumentRepository",
    "AuditRepository",
]

