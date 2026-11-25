"""Repository for Refunds."""

from typing import List, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.refund import Refund


class RefundRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, refund: Refund, commit: bool = True) -> Refund:
        self.db.add(refund)
        if commit:
            self.db.commit()
            self.db.refresh(refund)
        else:
            self.db.flush()
        return refund

    def get_by_id(self, refund_id: int) -> Optional[Refund]:
        stmt = select(Refund).where(Refund.id == refund_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_payment(self, payment_id: int) -> List[Refund]:
        stmt = (
            select(Refund)
            .where(Refund.payment_id == payment_id)
            .order_by(Refund.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def update_status(
        self,
        refund: Refund,
        status: str,
        provider_refund_id: Optional[str] = None,
        processed_at: Optional[datetime] = None,
    ) -> Refund:
        refund.status = status
        if provider_refund_id:
            refund.provider_refund_id = provider_refund_id
        if processed_at:
            refund.processed_at = processed_at
        self.db.commit()
        self.db.refresh(refund)
        return refund

