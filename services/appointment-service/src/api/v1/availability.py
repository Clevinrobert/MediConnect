"""
Doctor Availability & Slot Generation API Router
REST endpoint for retrieving real-time available appointment slots.
"""

from typing import List
from datetime import date
from fastapi import APIRouter, Query, HTTPException, Depends, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.slot_service import SlotService
from ...schemas import AvailableSlotSchema

router = APIRouter(tags=["Doctor Availability & Slots"])


@router.get("/doctors/{doctor_id}/available-slots", response_model=List[AvailableSlotSchema])
def get_doctor_available_slots(
    doctor_id: int,
    date_query: date = Query(..., alias="date", description="Target appointment date (YYYY-MM-DD)"),
    db: Session = Depends(get_db)
):
    """
    Computes real-time, non-conflicting bookable appointment slots for a doctor on a specific date.
    Excludes past slots, breaks, declared holidays, unavailable blocks, and existing active bookings.
    """
    try:
        slots = SlotService.generate_available_slots(db=db, doctor_id=doctor_id, target_date=date_query)
        return slots
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Slot generation error: {str(e)}")

