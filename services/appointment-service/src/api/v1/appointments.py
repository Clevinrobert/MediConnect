"""
Appointments API Router
REST endpoints for atomic appointment booking, double-booking prevention,
rescheduling, cancellations, and appointment history.
"""

from typing import List, Optional
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import select
from ...database import get_db
from ...models import PatientProfile
from ..dependencies import get_current_user, _parse_time_str
from ...security import RoleEnum
from ...services.booking_service import BookingService, PermissionDeniedError
from ...services.concurrency import AppointmentConflictError
from ...schemas import (
    AppointmentResponseSchema,
    AppointmentCreateSchema,
    AppointmentRescheduleSchema,
    AppointmentCancelSchema,
)

router = APIRouter(prefix="/appointments", tags=["Appointments"])


@router.post("", response_model=AppointmentResponseSchema, status_code=status.HTTP_201_CREATED)
def book_appointment(
    payload: AppointmentCreateSchema,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Atomically books a clinical appointment with concurrency row-level locking.
    Prevents double booking, overlapping slots, and booking outside availability.
    """
    roles = current_user.get("roles", [])

    # Determine target_patient_id
    if RoleEnum.PATIENT.value in roles:
        # Patient booking for themselves: lookup their patient profile
        patient = db.execute(
            select(PatientProfile).where(PatientProfile.user_id == current_user["id"])
        ).scalar_one_or_none()
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found for authenticated user."
            )
        target_patient_id = patient.id
    elif RoleEnum.RECEPTIONIST.value in roles or RoleEnum.ADMIN.value in roles:
        # Front-desk / Admin booking on behalf of a patient
        if not payload.patient_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="patient_id is required when booking as Receptionist or Admin."
            )
        target_patient_id = payload.patient_id
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account role is not authorized to book appointments."
        )

    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        appointment = BookingService.book_appointment(
            db=db,
            patient_id=target_patient_id,
            doctor_id=payload.doctor_id,
            appointment_date=payload.appointment_date,
            start_time=start_t,
            end_time=end_t,
            appointment_type=payload.appointment_type,
            reason_for_visit=payload.reason_for_visit,
            created_by_user_id=current_user["id"]
        )
        return appointment
    except AppointmentConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("", response_model=List[AppointmentResponseSchema])
def list_appointments(
    doctor_id: Optional[int] = Query(None),
    patient_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    target_date: Optional[date] = Query(None, alias="date"),
    upcoming_only: bool = Query(False),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Lists appointments filtered by role-based authorization.
    Patients see only their appointments; Doctors see only their consultations;
    Receptionists/Admins have operational oversight.
    """
    roles = current_user.get("roles", [])
    appointments = BookingService.list_appointments(
        db=db,
        requesting_user_id=current_user["id"],
        user_roles=roles,
        doctor_id=doctor_id,
        patient_id=patient_id,
        status=status_filter,
        target_date=target_date,
        upcoming_only=upcoming_only
    )
    return appointments


@router.get("/{appointment_id}", response_model=AppointmentResponseSchema)
def get_appointment(
    appointment_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves appointment details with backend ownership validation."""
    roles = current_user.get("roles", [])
    try:
        apt = BookingService.get_appointment(db, appointment_id, current_user["id"], roles)
        if not apt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")
        return apt
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/{appointment_id}/reschedule", response_model=AppointmentResponseSchema)
@router.post("/{appointment_id}/reschedule", response_model=AppointmentResponseSchema)
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentRescheduleSchema,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Reschedules an appointment to a new date and time slot with conflict protection."""
    roles = current_user.get("roles", [])
    new_start_t = _parse_time_str(payload.new_start_time)
    new_end_t = _parse_time_str(payload.new_end_time)

    try:
        updated = BookingService.reschedule_appointment(
            db=db,
            appointment_id=appointment_id,
            new_date=payload.new_date,
            new_start_time=new_start_t,
            new_end_time=new_end_t,
            requesting_user_id=current_user["id"],
            user_roles=roles,
            new_doctor_id=payload.new_doctor_id
        )
        return updated
    except AppointmentConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))


@router.post("/{appointment_id}/cancel", response_model=AppointmentResponseSchema)
def cancel_appointment(
    appointment_id: int,
    payload: AppointmentCancelSchema,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Cancels an existing appointment, immediately releasing the slot."""
    roles = current_user.get("roles", [])
    try:
        cancelled = BookingService.cancel_appointment(
            db=db,
            appointment_id=appointment_id,
            reason=payload.reason,
            requesting_user_id=current_user["id"],
            user_roles=roles
        )
        return cancelled
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except PermissionDeniedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

