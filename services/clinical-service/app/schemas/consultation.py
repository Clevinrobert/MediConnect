"""
Consultation Pydantic Schemas.
"""

from typing import Optional, List
from pydantic import BaseModel, Field


class ConsultationStartRequest(BaseModel):
    """Payload to start a clinical encounter for an appointment."""
    appointment_id: int = Field(..., description="ID of the confirmed appointment")


class ConsultationDraftRequest(BaseModel):
    """Payload to update ongoing consultation draft notes."""
    chief_complaint: str = Field(default="", description="Patient's primary symptoms/complaint")
    examination_notes: str = Field(default="", description="Objective physical examination findings")
    diagnosis: str = Field(default="", description="Diagnostic assessment")
    treatment_plan: str = Field(default="", description="Prescribed therapy, instructions, and next steps")


class ConsultationAmendmentRequest(BaseModel):
    """Payload to attach an auditable addendum to a completed consultation."""
    amendment_note: str = Field(..., min_length=3, description="Addendum clinical observations or post-visit note")
    reason: str = Field(..., min_length=3, description="Clinical reason justifying the addendum")


class AmendmentResponse(BaseModel):
    """Serialized consultation amendment."""
    id: int
    consultation_id: Optional[int] = None
    amended_by_name: str
    amendment_note: str
    reason: str
    created_at: Optional[str] = None


class PrescriptionSummaryItem(BaseModel):
    """Lightweight summary of an attached electronic prescription."""
    id: int
    prescription_number: str
    status: str
    issued_at: Optional[str] = None
    items_count: int = 0


class ConsultationResponse(BaseModel):
    """Full serialized consultation encounter."""
    id: int
    appointment_id: int
    patient_id: int
    patient_name: str
    doctor_id: int
    doctor_name: str
    status: str
    chief_complaint: str = ""
    examination_notes: str = ""
    diagnosis: str = ""
    treatment_plan: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    amendments: List[AmendmentResponse] = []
    prescriptions: List[PrescriptionSummaryItem] = []

