"""Refund Pydantic schemas."""

from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class RefundCreate(BaseModel):
    payment_id: int
    amount: Optional[Decimal] = Field(None, gt=0)
    reason: str = Field(..., max_length=255)


class RefundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    refund_uuid: str
    payment_id: int
    amount: Decimal
    reason: str
    status: str
    provider_refund_id: Optional[str] = None
    requested_by_id: Optional[int] = None
    processed_at: Optional[datetime] = None
    created_at: datetime

