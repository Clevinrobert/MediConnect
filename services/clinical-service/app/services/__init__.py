"""
Services Package for Clinical Service.
"""

from .consultation_service import ConsultationService
from .prescription_service import PrescriptionService
from .prescription_document_service import PrescriptionDocumentService
from .clinical_audit_service import ClinicalAuditService
from .appointment_client import AppointmentServiceClient, appointment_client

__all__ = [
    "ConsultationService",
    "PrescriptionService",
    "PrescriptionDocumentService",
    "ClinicalAuditService",
    "AppointmentServiceClient",
    "appointment_client",
]

