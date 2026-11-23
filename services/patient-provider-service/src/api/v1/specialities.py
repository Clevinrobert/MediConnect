"""
Specialities API Endpoints
REST endpoints for hospital clinical specialities.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.speciality_service import SpecialityService
from ...schemas import SpecialitySchema, SpecialityCreateSchema, SpecialityUpdateSchema
from ..dependencies import require_admin

router = APIRouter(prefix="/specialities", tags=["Specialities"])


@router.get("", response_model=List[SpecialitySchema], summary="List specialities")
def list_specialities(
    department_id: Optional[int] = Query(None, description="Filter by department ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    q: Optional[str] = Query(None, description="Search term for name or code"),
    db: Session = Depends(get_db)
):
    """Lists clinical specialities."""
    return SpecialityService.list_specialities(db, department_id=department_id, is_active=is_active, search_query=q)


@router.get("/{speciality_id}", response_model=SpecialitySchema, summary="Get speciality details")
def get_speciality(speciality_id: int, db: Session = Depends(get_db)):
    """Retrieves speciality details by ID."""
    spec = SpecialityService.get_speciality(db, speciality_id)
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speciality with ID {speciality_id} not found."
        )
    return spec


@router.post("", response_model=SpecialitySchema, status_code=status.HTTP_201_CREATED, summary="Create speciality (Admin only)")
def create_speciality(
    payload: SpecialityCreateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Creates a new clinical speciality."""
    try:
        return SpecialityService.create_speciality(
            db=db,
            name=payload.name,
            code=payload.code,
            department_id=payload.department_id,
            description=payload.description or ""
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.put("/{speciality_id}", response_model=SpecialitySchema, summary="Update speciality (Admin only)")
def update_speciality(
    speciality_id: int,
    payload: SpecialityUpdateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Updates speciality details."""
    try:
        kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
        return SpecialityService.update_speciality(db, speciality_id, **kwargs)
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))
