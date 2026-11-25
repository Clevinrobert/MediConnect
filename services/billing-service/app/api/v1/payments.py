"""Payment API endpoints."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.payment import PaymentCreate, PaymentResponse
from app.services.payment_service import PaymentService
from app.services.invoice_service import InvoiceService
from app.api.dependencies import AuthenticatedUser, get_current_user

router = APIRouter()


@router.post("/", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
async def process_payment(
    payload: PaymentCreate,
    idempotency_key_header: Optional[str] = Header(None, alias="Idempotency-Key"),
    x_idempotency_key_header: Optional[str] = Header(None, alias="X-Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    invoice_service = InvoiceService(db)
    invoice = invoice_service.get_invoice(payload.invoice_id)

    # Patient can only pay for own invoice
    if current_user.is_patient and invoice.patient_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot pay for an invoice belonging to another patient",
        )

    resolved_idempotency_key = (
        payload.idempotency_key
        or idempotency_key_header
        or x_idempotency_key_header
    )

    payment_service = PaymentService(db)
    payment = await payment_service.process_payment(
        invoice_id=payload.invoice_id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        payment_token=payload.payment_token,
        idempotency_key=resolved_idempotency_key,
        currency=payload.currency,
        current_user=current_user,
    )
    return payment


@router.get("/invoice/{invoice_id}", response_model=List[PaymentResponse])
def get_payments_for_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    invoice_service = InvoiceService(db)
    invoice = invoice_service.get_invoice(invoice_id)

    if current_user.is_patient and invoice.patient_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden to payments for this invoice",
        )

    from app.repositories.payment_repository import PaymentRepository
    repo = PaymentRepository(db)
    return repo.get_by_invoice(invoice_id)

