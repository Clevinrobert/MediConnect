"""Refund API endpoints."""

from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.refund import RefundCreate, RefundResponse
from app.services.refund_service import RefundService
from app.repositories.refund_repository import RefundRepository
from app.api.dependencies import (
    AuthenticatedUser,
    require_admin,
    require_doctor_or_admin,
)

router = APIRouter()


@router.post("/", response_model=RefundResponse, status_code=status.HTTP_201_CREATED)
async def process_refund(
    payload: RefundCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_admin),
):
    service = RefundService(db)
    refund = await service.process_refund(
        payment_id=payload.payment_id,
        amount=payload.amount,
        reason=payload.reason,
        requested_by_id=current_user.id,
    )
    return refund


@router.get("/payment/{payment_id}", response_model=List[RefundResponse])
def get_refunds_for_payment(
    payment_id: int,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_doctor_or_admin),
):
    repo = RefundRepository(db)
    return repo.get_by_payment(payment_id)

