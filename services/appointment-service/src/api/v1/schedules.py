"""
Doctor Self-Service Schedules API Router
REST endpoints for doctor working hours, breaks, holidays, and unavailable periods.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import select
from ...database import get_db
from ...models import DoctorProfile
from ..dependencies import require_role, _parse_time_str
from ...security import RoleEnum
from ...services.schedule_service import ScheduleService
from ...schemas import (
    DoctorScheduleSchema,
    DoctorScheduleCreateSchema,
    DoctorBreakSchema,
    DoctorBreakCreateSchema,
    DoctorHolidaySchema,
    DoctorHolidayCreateSchema,
    DoctorUnavailablePeriodSchema,
    DoctorUnavailablePeriodCreateSchema,
)

router = APIRouter(tags=["Doctor Scheduling & Availability"])


def _get_doctor_profile_id(db: Session, user_id: int) -> int:
    doctor = db.execute(
        select(DoctorProfile).where(DoctorProfile.user_id == user_id)
    ).scalar_one_or_none()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found for authenticated doctor."
        )
    return doctor.id


@router.get("/schedules", response_model=List[DoctorScheduleSchema])
def get_my_schedules(
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Retrieves authenticated doctor's working shifts."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    return ScheduleService.get_doctor_schedules(db, doc_id)


@router.post("/schedules", response_model=DoctorScheduleSchema, status_code=status.HTTP_201_CREATED)
def create_my_schedule(
    payload: DoctorScheduleCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Creates a new weekly working shift for the authenticated doctor."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        sched = ScheduleService.create_or_update_schedule(
            db=db,
            doctor_id=doc_id,
            weekday=payload.weekday,
            start_time=start_t,
            end_time=end_t,
            slot_duration_minutes=payload.slot_duration_minutes,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until
        )
        return sched
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_schedule(
    schedule_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Deletes a working shift for the authenticated doctor."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    deleted = ScheduleService.delete_schedule(db, schedule_id, doc_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found or not owned by doctor.")


@router.get("/breaks", response_model=List[DoctorBreakSchema])
def get_my_breaks(
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Retrieves authenticated doctor's scheduled breaks."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    return ScheduleService.get_doctor_breaks(db, doc_id)


@router.post("/breaks", response_model=DoctorBreakSchema, status_code=status.HTTP_201_CREATED)
def create_my_break(
    payload: DoctorBreakCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Adds a scheduled break during working hours."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    start_t = _parse_time_str(payload.start_time)
    end_t = _parse_time_str(payload.end_time)

    try:
        b = ScheduleService.create_or_update_break(
            db=db,
            doctor_id=doc_id,
            start_time=start_t,
            end_time=end_t,
            description=payload.description,
            weekday=payload.weekday
        )
        return b
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/breaks/{break_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_break(
    break_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Deletes a scheduled break."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    deleted = ScheduleService.delete_break(db, break_id, doc_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Break not found.")


@router.get("/holidays", response_model=List[DoctorHolidaySchema])
def get_my_holidays(
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Retrieves declared holidays."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    return ScheduleService.get_doctor_holidays(db, doc_id)


@router.post("/holidays", response_model=DoctorHolidaySchema, status_code=status.HTTP_201_CREATED)
def create_my_holiday(
    payload: DoctorHolidayCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Registers a holiday/day off."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    try:
        h = ScheduleService.create_holiday(
            db=db,
            doctor_id=doc_id,
            holiday_date=payload.holiday_date,
            description=payload.description
        )
        return h
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_holiday(
    holiday_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Deletes a registered holiday."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    deleted = ScheduleService.delete_holiday(db, holiday_id, doc_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Holiday not found.")


@router.get("/unavailable-periods", response_model=List[DoctorUnavailablePeriodSchema])
@router.get("/unavailabilities", response_model=List[DoctorUnavailablePeriodSchema])
def get_my_unavailable_periods(
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Retrieves unavailable intervals."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    return ScheduleService.get_unavailable_periods(db, doc_id)


@router.post("/unavailable-periods", response_model=DoctorUnavailablePeriodSchema, status_code=status.HTTP_201_CREATED)
@router.post("/unavailabilities", response_model=DoctorUnavailablePeriodSchema, status_code=status.HTTP_201_CREATED)
def create_my_unavailable_period(
    payload: DoctorUnavailablePeriodCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Registers an unavailable time range."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    try:
        p = ScheduleService.create_unavailable_period(
            db=db,
            doctor_id=doc_id,
            start_datetime=payload.start_datetime,
            end_datetime=payload.end_datetime,
            reason=payload.reason,
            user_id=current_user["id"]
        )
        return p
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete("/unavailable-periods/{period_id}", status_code=status.HTTP_204_NO_CONTENT)
@router.delete("/unavailabilities/{period_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_unavailable_period(
    period_id: int,
    current_user: dict = Depends(require_role([RoleEnum.DOCTOR.value])),
    db: Session = Depends(get_db)
):
    """Deletes an unavailable period."""
    doc_id = _get_doctor_profile_id(db, current_user["id"])
    deleted = ScheduleService.delete_unavailable_period(db, period_id, doc_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unavailable period not found.")

