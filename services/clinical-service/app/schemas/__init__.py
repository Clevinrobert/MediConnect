"""
Schemas Package for Clinical Service.
"""

from .health import HealthResponse, ReadinessResponse, DatabaseHealthInfo
from .consultation import (
    ConsultationStartRequest,
    ConsultationDraftRequest,
    ConsultationAmendmentRequest,
    AmendmentResponse,
    PrescriptionSummaryItem,
    ConsultationResponse,
)
from .prescription import (
    MedicationItemSchema,
    PrescriptionCreateRequest,
    PrescriptionUpdateRequest,
    PrescriptionCancelRequest,
    DocumentInfoSchema,
    PrescriptionResponse,
)
from .patient_history import (
    HistoryAmendmentItem,
    HistoryConsultationItem,
    HistoryPrescriptionItem,
    PatientClinicalHistoryResponse,
)
from .document import PrescriptionDocumentResponse, DocumentVerifyResponse
from .audit import ClinicalAuditItem, ClinicalAuditListResponse

__all__ = [
    "HealthResponse",
    "ReadinessResponse",
    "DatabaseHealthInfo",
    "ConsultationStartRequest",
    "ConsultationDraftRequest",
    "ConsultationAmendmentRequest",
    "AmendmentResponse",
    "PrescriptionSummaryItem",
    "ConsultationResponse",
    "MedicationItemSchema",
    "PrescriptionCreateRequest",
    "PrescriptionUpdateRequest",
    "PrescriptionCancelRequest",
    "DocumentInfoSchema",
    "PrescriptionResponse",
    "HistoryAmendmentItem",
    "HistoryConsultationItem",
    "HistoryPrescriptionItem",
    "PatientClinicalHistoryResponse",
    "PrescriptionDocumentResponse",
    "DocumentVerifyResponse",
    "ClinicalAuditItem",
    "ClinicalAuditListResponse",
]
