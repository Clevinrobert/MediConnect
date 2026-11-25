"""
Prescriptions API Router
REST endpoints for electronic prescription drafting, medication items,
issuance, cancellation, and retrieval.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user, require_role
from app.core.security import AuthenticatedPrincipal, RoleEnum
from app.services.prescription_service import PrescriptionService
from app.schemas.prescription import (
    PrescriptionCreateRequest,
    PrescriptionUpdateRequest,
    PrescriptionCancelRequest,
    PrescriptionResponse,
)

router = APIRouter(prefix="/prescriptions", tags=["Prescriptions"])


@router.get("", response_model=List[PrescriptionResponse])
def list_prescriptions(
    patient_id: Optional[int] = Query(None),
    doctor_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    request: Request = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """
    Lists prescriptions scoped to caller's permitted role.
    Patients view their own; Doctors view prescriptions authored by them.
    Receptionists and Administrators are strictly blocked.
    """
    client_ip = request.client.host if request and request.client else None
    try:
        total, items = PrescriptionService.list_prescriptions(
            db=db,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            patient_id=patient_id,
            doctor_id=doctor_id,
            status=status_filter,
            page=page,
            page_size=page_size,
            ip_address=client_ip,
        )
        return items
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))


@router.post("", response_model=PrescriptionResponse, status_code=status.HTTP_201_CREATED)
def create_prescription(
    payload: PrescriptionCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """Creates a new electronic prescription draft."""
    client_ip = request.client.host if request.client else None
    try:
        items_data = [item.model_dump() for item in payload.items]
        prescription = PrescriptionService.create_prescription_draft(
            db=db,
            consultation_id=payload.consultation_id,
            clinical_notes=payload.clinical_notes or "",
            items=items_data,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return prescription
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.get("/{prescription_id}", response_model=PrescriptionResponse)
def get_prescription(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
):
    """Retrieves prescription details with object-level authorization."""
    client_ip = request.client.host if request.client else None
    try:
        prescription = PrescriptionService.get_prescription(
            db=db,
            prescription_id=prescription_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        return prescription
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))


@router.put("/{prescription_id}/draft", response_model=PrescriptionResponse)
def update_prescription_draft(
    prescription_id: int,
    payload: PrescriptionUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """Updates a draft prescription and replaces line items."""
    client_ip = request.client.host if request.client else None
    items_data = [item.model_dump() for item in payload.items] if payload.items is not None else None
    try:
        updated = PrescriptionService.update_prescription_draft(
            db=db,
            prescription_id=prescription_id,
            clinical_notes=payload.clinical_notes,
            items=items_data,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return updated
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.post("/{prescription_id}/issue", response_model=PrescriptionResponse)
def issue_prescription(
    prescription_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """Formally issues an electronic prescription. Locked against further modification."""
    client_ip = request.client.host if request.client else None
    try:
        issued = PrescriptionService.issue_prescription(
            db=db,
            prescription_id=prescription_id,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return issued
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@router.post("/{prescription_id}/cancel", response_model=PrescriptionResponse)
def cancel_prescription(
    prescription_id: int,
    payload: PrescriptionCancelRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthenticatedPrincipal = Depends(require_role([RoleEnum.DOCTOR.value])),
):
    """Cancels a prescription with a mandatory clinical reason."""
    client_ip = request.client.host if request.client else None
    try:
        cancelled = PrescriptionService.cancel_prescription(
            db=db,
            prescription_id=prescription_id,
            reason=payload.reason,
            requesting_user_id=current_user.user_id,
            user_roles=current_user.roles,
            ip_address=client_ip,
        )
        db.commit()
        return cancelled
    except PermissionError as pe:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

