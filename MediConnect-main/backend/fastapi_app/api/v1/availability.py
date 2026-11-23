"""
Doctor Availability & Slot Generation API Endpoints
REST endpoint for retrieving real-time available appointment slots.
"""

from typing import List
from datetime import date
from fastapi import APIRouter, Query, HTTPException, status
from shared.services.scheduling_service import SchedulingService
from schemas.scheduling import AvailableSlotSchema

router = APIRouter(tags=["Doctor Availability & Slots"])


@router.get("/doctors/{doctor_id}/available-slots", response_model=List[AvailableSlotSchema])
def get_doctor_available_slots(
    doctor_id: int,
    date_query: date = Query(..., alias="date", description="Target appointment date (YYYY-MM-DD)")
):
    """
    Computes real-time, non-conflicting bookable appointment slots for a doctor on a specific date.
    Excludes past slots, breaks, declared holidays, unavailable blocks, and existing active bookings.
    """
    try:
        slots = SchedulingService.generate_available_slots(doctor_id, date_query)
        return slots
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Slot generation error: {str(e)}")
