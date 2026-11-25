"""Payment Pydantic schemas."""

from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class PaymentCreate(BaseModel):
    invoice_id: int
    amount: Decimal = Field(..., gt=0)
    payment_method: str = Field(default="credit_card")
    idempotency_key: Optional[str] = None
    currency: Optional[str] = None
    payment_token: Optional[str] = None


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_uuid: str
    invoice_id: int
    patient_id: int
    provider: str
    provider_transaction_id: Optional[str] = None
    amount: Decimal
    currency: str
    status: str
    payment_method: str
    idempotency_key: Optional[str] = None
    initiated_at: datetime
    completed_at: Optional[datetime] = None
    created_at: datetime

