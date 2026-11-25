"""
Patient Medical History Pydantic Schemas.
"""

from typing import Optional, List
from pydantic import BaseModel


class HistoryAmendmentItem(BaseModel):
    """Addendum summary in clinical history."""
    id: int
    amended_by_name: str
    amendment_note: str
    reason: str
    created_at: Optional[str] = None


class HistoryConsultationItem(BaseModel):
    """Completed consultation encounter summary."""
    id: int
    appointment_id: int
    doctor_name: str
    department_name: str = "General"
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    chief_complaint: str = ""
    examination_notes: str = ""
    diagnosis: str = ""
    treatment_plan: str = ""
    amendments: List[HistoryAmendmentItem] = []


class HistoryPrescriptionItem(BaseModel):
    """Issued prescription summary in patient history."""
    id: int
    prescription_number: str
    doctor_name: str
    status: str
    created_at: Optional[str] = None
    issued_at: Optional[str] = None
    items_count: int = 0
    medications: List[str] = []


class PatientClinicalHistoryResponse(BaseModel):
    """Paginated patient medical history response."""
    patient_id: int
    patient_name: str
    total_consultations: int
    page: int
    page_size: int
    consultations: List[HistoryConsultationItem] = []
    prescriptions: List[HistoryPrescriptionItem] = []

