"""Transaction Pydantic schemas."""

from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_uuid: str
    payment_id: Optional[int] = None
    invoice_id: int
    transaction_type: str
    amount: Decimal
    currency: str
    status: str
    reference: Optional[str] = None
    created_at: datetime

