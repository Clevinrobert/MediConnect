"""Transaction audit history API endpoints."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.transaction import TransactionResponse
from app.repositories.transaction_repository import TransactionRepository
from app.services.invoice_service import InvoiceService
from app.api.dependencies import AuthenticatedUser, get_current_user

router = APIRouter()


@router.get("/invoice/{invoice_id}", response_model=List[TransactionResponse])
def get_transactions_for_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    invoice_service = InvoiceService(db)
    invoice = invoice_service.get_invoice(invoice_id)

    if current_user.is_patient and invoice.patient_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden to transactions for this invoice",
        )

    repo = TransactionRepository(db)
    return repo.get_by_invoice(invoice_id)

