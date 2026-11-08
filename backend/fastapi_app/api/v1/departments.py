"""
Departments & Specialities API Endpoints
REST endpoints for hospital clinical taxonomy.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from dependencies.auth import get_current_user, require_role
from shared.permissions.rbac import RoleEnum
from shared.services.department_service import DepartmentService
from schemas.profile import (
    DepartmentSchema,
    DepartmentDetailSchema,
    DepartmentCreateSchema,
    SpecialitySchema,
    SpecialityCreateSchema,
)

router = APIRouter(tags=["Departments & Specialities"])


@router.get("/departments", response_model=List[DepartmentSchema])
def list_departments(is_active: Optional[bool] = Query(True)):
    """Lists clinical departments in the hospital."""
    return DepartmentService.list_departments(is_active=is_active)


@router.post("/departments", response_model=DepartmentSchema, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Creates a new clinical department (Hospital Administrator authority required)."""
    try:
        dept = DepartmentService.create_department(
            name=payload.name,
            code=payload.code,
            description=payload.description or "",
            head_of_department_id=payload.head_of_department_id
        )
        return dept
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not create department: {str(e)}")


@router.get("/departments/{department_id}", response_model=DepartmentDetailSchema)
def get_department(department_id: int):
    """Retrieves detailed information for a specific department including active specialities."""
    dept = DepartmentService.get_department(department_id)
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Department {department_id} not found.")
    return dept


@router.get("/specialities", response_model=List[SpecialitySchema])
def list_specialities(
    department_id: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(True)
):
    """Lists medical specialities, optionally filtered by parent department."""
    return DepartmentService.list_specialities(department_id=department_id, is_active=is_active)


@router.post("/specialities", response_model=SpecialitySchema, status_code=status.HTTP_201_CREATED)
def create_speciality(
    payload: SpecialityCreateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Creates a new clinical speciality (Hospital Administrator authority required)."""
    try:
        spec = DepartmentService.create_speciality(
            name=payload.name,
            code=payload.code,
            department_id=payload.department_id,
            description=payload.description or ""
        )
        return spec
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not create speciality: {str(e)}")
