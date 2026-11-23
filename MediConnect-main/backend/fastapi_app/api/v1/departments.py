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
    DepartmentUpdateSchema,
    SpecialitySchema,
    SpecialityCreateSchema,
    SpecialityUpdateSchema,
    StatusToggleSchema,
    DoctorDepartmentAssignSchema,
    DoctorSpecialitiesAssignSchema,
)

router = APIRouter(tags=["Departments & Specialities"])


@router.get("/departments", response_model=List[DepartmentSchema])
def list_departments(
    is_active: Optional[bool] = Query(True),
    q: Optional[str] = Query(None)
):
    """Lists clinical departments in the hospital."""
    return DepartmentService.list_departments(is_active=is_active, search_query=q)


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


@router.put("/departments/{department_id}", response_model=DepartmentDetailSchema)
def update_department(
    department_id: int,
    payload: DepartmentUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Updates a clinical department (Hospital Administrator authority required)."""
    try:
        kwargs = {}
        if payload.name is not None:
            kwargs["name"] = payload.name
        if payload.code is not None:
            kwargs["code"] = payload.code
        if payload.description is not None:
            kwargs["description"] = payload.description
        if payload.head_of_department_id is not None:
            kwargs["head_of_department_id"] = payload.head_of_department_id
        if payload.is_active is not None:
            kwargs["is_active"] = payload.is_active

        dept = DepartmentService.update_department(department_id, **kwargs)
        return dept
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not update department: {str(e)}")


@router.patch("/departments/{department_id}/status", response_model=DepartmentDetailSchema)
def set_department_status(
    department_id: int,
    payload: StatusToggleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Activates or deactivates a clinical department (Hospital Administrator authority required)."""
    try:
        dept = DepartmentService.set_department_status(department_id, payload.is_active)
        return dept
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not toggle department status: {str(e)}")


@router.get("/specialities", response_model=List[SpecialitySchema])
def list_specialities(
    department_id: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(True),
    q: Optional[str] = Query(None)
):
    """Lists medical specialities, optionally filtered by parent department."""
    return DepartmentService.list_specialities(department_id=department_id, is_active=is_active, search_query=q)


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


@router.put("/specialities/{speciality_id}", response_model=SpecialitySchema)
def update_speciality(
    speciality_id: int,
    payload: SpecialityUpdateSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Updates a clinical speciality (Hospital Administrator authority required)."""
    try:
        kwargs = {}
        if payload.name is not None:
            kwargs["name"] = payload.name
        if payload.code is not None:
            kwargs["code"] = payload.code
        if payload.department_id is not None:
            kwargs["department_id"] = payload.department_id
        if payload.description is not None:
            kwargs["description"] = payload.description
        if payload.is_active is not None:
            kwargs["is_active"] = payload.is_active

        spec = DepartmentService.update_speciality(speciality_id, **kwargs)
        return spec
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not update speciality: {str(e)}")


@router.patch("/specialities/{speciality_id}/status", response_model=SpecialitySchema)
def set_speciality_status(
    speciality_id: int,
    payload: StatusToggleSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Activates or deactivates a clinical speciality (Hospital Administrator authority required)."""
    try:
        spec = DepartmentService.set_speciality_status(speciality_id, payload.is_active)
        return spec
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not toggle speciality status: {str(e)}")


@router.post("/doctors/{doctor_id}/department")
def assign_doctor_department(
    doctor_id: int,
    payload: DoctorDepartmentAssignSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Assigns or updates a doctor's primary department (Hospital Administrator authority required)."""
    try:
        res = DepartmentService.assign_doctor_department(doctor_id, payload.department_id)
        return res
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not assign doctor department: {str(e)}")


@router.post("/doctors/{doctor_id}/specialities")
def assign_doctor_specialities(
    doctor_id: int,
    payload: DoctorSpecialitiesAssignSchema,
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Assigns or updates a doctor's clinical specialities (Hospital Administrator authority required)."""
    try:
        res = DepartmentService.assign_doctor_specialities(
            doctor_id,
            payload.speciality_ids,
            payload.primary_speciality_id
        )
        return res
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not assign doctor specialities: {str(e)}")
