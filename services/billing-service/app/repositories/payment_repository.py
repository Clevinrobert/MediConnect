"""Repository for Payments."""

from typing import List, Optional
from datetime import datetime
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.payment import Payment, PaymentStatus


class PaymentRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, payment: Payment) -> Payment:
        try:
            self.db.add(payment)
            self.db.commit()
            self.db.refresh(payment)
            return payment
        except Exception:
            self.db.rollback()
            raise

    def get_by_id(self, payment_id: int) -> Optional[Payment]:
        stmt = select(Payment).where(Payment.id == payment_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id_for_update(self, payment_id: int) -> Optional[Payment]:
        """Fetch payment with row-level lock (FOR UPDATE)."""
        stmt = select(Payment).where(Payment.id == payment_id).with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_uuid(self, payment_uuid: str) -> Optional[Payment]:
        stmt = select(Payment).where(Payment.payment_uuid == payment_uuid)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_idempotency_key(self, idempotency_key: str) -> Optional[Payment]:
        stmt = select(Payment).where(Payment.idempotency_key == idempotency_key)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_inflight_payment(self, invoice_id: int, amount: Decimal) -> Optional[Payment]:
        """Find an existing in-flight payment intent for the same invoice and amount."""
        stmt = (
            select(Payment)
            .where(
                Payment.invoice_id == invoice_id,
                Payment.amount == amount,
                Payment.status.in_([
                    PaymentStatus.PENDING,
                    PaymentStatus.PROCESSING,
                    PaymentStatus.REQUIRES_RECONCILIATION,
                ]),
            )
            .order_by(Payment.created_at.desc())
        )
        return self.db.execute(stmt).scalars().first()

    def get_by_invoice(self, invoice_id: int) -> List[Payment]:
        stmt = (
            select(Payment)
            .where(Payment.invoice_id == invoice_id)
            .order_by(Payment.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def update_status(
        self,
        payment: Payment,
        status: str,
        provider_transaction_id: Optional[str] = None,
        completed_at: Optional[datetime] = None,
        commit: bool = True,
    ) -> Payment:
        payment.status = status
        if provider_transaction_id:
            payment.provider_transaction_id = provider_transaction_id
        if completed_at:
            payment.completed_at = completed_at
        if commit:
            self.db.commit()
            self.db.refresh(payment)
        else:
            self.db.flush()
        return payment

