"""Invoice API endpoints."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.invoice import InvoiceCreate, InvoiceResponse
from app.services.invoice_service import InvoiceService
from app.api.dependencies import (
    AuthenticatedUser,
    get_current_user,
    require_doctor_or_admin,
)

router = APIRouter()


@router.post("/", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def create_invoice(
    payload: InvoiceCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_doctor_or_admin),
):
    service = InvoiceService(db)
    items_dicts = [item.model_dump() for item in payload.items]
    invoice = await service.create_invoice(
        patient_id=payload.patient_id,
        appointment_id=payload.appointment_id,
        currency=payload.currency,
        items=items_dicts,
        due_at=payload.due_at,
    )
    return invoice


@router.get("/", response_model=List[InvoiceResponse])
def list_invoices(
    patient_id: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    service = InvoiceService(db)
    if current_user.is_patient:
        return service.get_patient_invoices(current_user.id, skip=skip, limit=limit)

    # Doctor or Admin
    if patient_id is not None:
        return service.get_patient_invoices(patient_id, skip=skip, limit=limit)
    return service.list_all_invoices(skip=skip, limit=limit)


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    service = InvoiceService(db)
    invoice = service.get_invoice(invoice_id)
    if current_user.is_patient and invoice.patient_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden to this invoice",
        )
    return invoice

