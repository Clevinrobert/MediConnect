"""
Departments API Endpoints
REST endpoints for hospital clinical departments.
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from ...database import get_db
from ...services.department_service import DepartmentService
from ...schemas import (
    DepartmentSchema,
    DepartmentDetailSchema,
    DepartmentCreateSchema,
    DepartmentUpdateSchema,
    StatusToggleSchema,
)
from ..dependencies import require_admin, get_current_user

router = APIRouter(prefix="/departments", tags=["Departments"])


@router.get("", response_model=List[DepartmentSchema], summary="List departments")
def list_departments(
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    q: Optional[str] = Query(None, description="Search term for name or code"),
    db: Session = Depends(get_db)
):
    """Lists clinical departments."""
    return DepartmentService.list_departments(db, is_active=is_active, search_query=q)


@router.get("/{department_id}", response_model=DepartmentDetailSchema, summary="Get department details")
def get_department(department_id: int, db: Session = Depends(get_db)):
    """Retrieves department details with associated specialities."""
    dept = DepartmentService.get_department(db, department_id)
    if not dept:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Department with ID {department_id} not found."
        )
    return dept


@router.post("", response_model=DepartmentSchema, status_code=status.HTTP_201_CREATED, summary="Create department (Admin only)")
def create_department(
    payload: DepartmentCreateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Creates a new clinical department."""
    try:
        return DepartmentService.create_department(
            db=db,
            name=payload.name,
            code=payload.code,
            description=payload.description or "",
            head_of_department_id=payload.head_of_department_id
        )
    except ValueError as err:
        status_code = (
            status.HTTP_409_CONFLICT
            if ("already exists" in str(err) or "already registered" in str(err))
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=str(err))


@router.put("/{department_id}", response_model=DepartmentSchema, summary="Update department (Admin only)")
def update_department(
    department_id: int,
    payload: DepartmentUpdateSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Updates department details."""
    try:
        kwargs = {k: v for k, v in payload.model_dump().items() if v is not None}
        return DepartmentService.update_department(db, department_id, **kwargs)
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))


@router.patch("/{department_id}/status", response_model=DepartmentSchema, summary="Toggle department active status (Admin only)")
def set_department_status(
    department_id: int,
    payload: StatusToggleSchema,
    db: Session = Depends(get_db),
    current_admin: Dict[str, Any] = Depends(require_admin)
):
    """Activates or deactivates a department."""
    try:
        return DepartmentService.set_department_status(db, department_id, payload.is_active)
    except ValueError as err:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(err).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(err))
