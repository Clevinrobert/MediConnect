"""
Internal Cross-Service Appointments API Router
Authenticated machine-to-machine endpoints for Clinical, Telehealth, and Billing Services.
"""

import hmac
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, status, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from src.database import get_db
from src.config import settings
from src.models import Appointment
from src.services.booking_service import BookingService

router = APIRouter(prefix="/internal/appointments", tags=["Internal Cross-Service Appointments"])


class AppointmentClinicalStatusUpdate(BaseModel):
    status: str = Field(..., description="Target status: IN_PROGRESS or COMPLETED")
    doctor_id: int = Field(..., description="Authoritative assigned doctor ID")
    consultation_id: Optional[int] = Field(None, description="Clinical consultation ID")


@router.get("/{appointment_id}")
def get_internal_appointment(
    appointment_id: int,
    x_internal_service_key: Optional[str] = Header(None, alias="X-Internal-Service-Key"),
    db: Session = Depends(get_db),
):
    """
    Internal machine-to-machine endpoint to retrieve appointment validation details.
    Used by Telehealth Service and Billing Service.
    """
    expected_key = settings.SECRET_KEY
    if not x_internal_service_key or not hmac.compare_digest(x_internal_service_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: Invalid or missing internal service key.",
        )

    appt = db.get(Appointment, appointment_id)
    if not appt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment {appointment_id} not found.",
        )

    return {
        "id": appt.id,
        "patient_id": appt.patient_id,
        "doctor_id": appt.doctor_id,
        "doctor_user_id": appt.doctor_id,
        "status": appt.status,
        "reason_for_visit": appt.reason_for_visit or "",
        "appointment_date": str(appt.appointment_date),
        "start_time": str(appt.start_time),
        "end_time": str(appt.end_time),
    }


@router.post("/{appointment_id}/clinical-status")
def update_clinical_status(
    appointment_id: int,
    payload: AppointmentClinicalStatusUpdate,
    x_internal_service_key: Optional[str] = Header(None, alias="X-Internal-Service-Key"),
    db: Session = Depends(get_db),
):
    """
    Internal machine-to-machine endpoint for Clinical Service.
    Transitions an appointment status to IN_PROGRESS or COMPLETED.
    """
    expected_key = settings.SECRET_KEY
    if not x_internal_service_key or not hmac.compare_digest(x_internal_service_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied: Invalid or missing internal service key.",
        )

    try:
        result = BookingService.update_clinical_status(
            db=db,
            appointment_id=appointment_id,
            new_status=payload.status,
            doctor_id=payload.doctor_id,
            consultation_id=payload.consultation_id,
        )
        db.commit()
        return result
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
