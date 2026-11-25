"""
Prescription Pydantic Schemas.
"""

from typing import Optional, List
from pydantic import BaseModel, Field


class MedicationItemSchema(BaseModel):
    """Individual prescribed medication line item."""
    id: Optional[int] = None
    medication_name: str = Field(..., min_length=1, description="Generic or brand medication name")
    strength: Optional[str] = Field(default="", description="Dosage strength (e.g. 500mg, 10ml)")
    dosage: str = Field(..., min_length=1, description="Dose per administration (e.g. 1 tablet)")
    route: Optional[str] = Field(default="Oral", description="Administration route (e.g. Oral, IV, Topical)")
    frequency: str = Field(..., min_length=1, description="Frequency (e.g. Twice daily after meals)")
    duration: str = Field(..., min_length=1, description="Treatment course (e.g. 7 days)")
    quantity: str = Field(..., min_length=1, description="Total dispensed quantity (e.g. 14 tablets)")
    instructions: Optional[str] = Field(default="", description="Special patient instructions")


class PrescriptionCreateRequest(BaseModel):
    """Payload to create a new draft electronic prescription."""
    consultation_id: int = Field(..., description="ID of the associated consultation")
    clinical_notes: Optional[str] = Field(default="", description="General prescription notes or warnings")
    items: List[MedicationItemSchema] = Field(..., min_length=1, description="At least one medication item")


class PrescriptionUpdateRequest(BaseModel):
    """Payload to update an active draft prescription."""
    clinical_notes: Optional[str] = None
    items: Optional[List[MedicationItemSchema]] = None


class PrescriptionCancelRequest(BaseModel):
    """Payload to cancel an issued or draft prescription."""
    reason: str = Field(..., min_length=3, description="Mandatory clinical or administrative cancellation reason")


class DocumentInfoSchema(BaseModel):
    """Summary of attached generated PDF document."""
    document_uuid: str
    file_size_bytes: int
    generated_at: Optional[str] = None


class PrescriptionResponse(BaseModel):
    """Full serialized prescription response schema."""
    id: int
    consultation_id: int
    patient_id: int
    patient_name: str
    doctor_id: int
    doctor_name: str
    prescription_number: str
    status: str
    clinical_notes: str = ""
    issued_at: Optional[str] = None
    cancellation_reason: Optional[str] = ""
    cancelled_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    items: List[MedicationItemSchema] = []
    document: Optional[DocumentInfoSchema] = None

