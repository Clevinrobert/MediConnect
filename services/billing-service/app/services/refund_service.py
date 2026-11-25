"""Business logic for Refund processing with single-transaction atomicity and concurrency protection."""

from typing import Optional
from datetime import datetime
from decimal import Decimal
from sqlalchemy.orm import Session
from app.models.payment import Payment, PaymentStatus
from app.models.refund import Refund
from app.models.transaction import Transaction
from app.repositories.payment_repository import PaymentRepository
from app.repositories.refund_repository import RefundRepository
from app.repositories.transaction_repository import TransactionRepository
from app.repositories.invoice_repository import InvoiceRepository
from app.providers.base import BasePaymentProvider
from app.providers.mock_payment_provider import MockPaymentProvider
from app.core.exceptions import (
    PaymentNotFoundException,
    RefundException,
)
from app.core.logging import logger


class RefundService:
    def __init__(
        self,
        db: Session,
        payment_provider: Optional[BasePaymentProvider] = None,
    ):
        self.db = db
        self.payment_repo = PaymentRepository(db)
        self.refund_repo = RefundRepository(db)
        self.transaction_repo = TransactionRepository(db)
        self.invoice_repo = InvoiceRepository(db)
        self.provider = payment_provider or MockPaymentProvider()

    async def process_refund(
        self,
        payment_id: int,
        reason: str,
        amount: Optional[Decimal] = None,
        requested_by_id: Optional[int] = None,
    ) -> Refund:
        # Step 1: Acquire row-level lock on payment to serialize concurrent refund requests
        payment = self.payment_repo.get_by_id_for_update(payment_id)
        if not payment:
            raise PaymentNotFoundException(payment_id)

        if payment.status not in ("succeeded", "partially_refunded"):
            raise RefundException(f"Cannot refund payment with status '{payment.status}'")

        # Step 2: Calculate remaining refundable balance under row lock
        existing_refunds = self.refund_repo.get_by_payment(payment_id)
        total_refunded = sum(
            (r.amount for r in existing_refunds if r.status == "succeeded"),
            Decimal("0.00"),
        )
        remaining = payment.amount - total_refunded

        refund_amount = amount if amount is not None else remaining
        if refund_amount <= Decimal("0.00") or refund_amount > remaining:
            raise RefundException(
                f"Invalid refund amount: {refund_amount}. Remaining refundable: {remaining}"
            )

        # Step 3: Dispatch refund via provider
        try:
            result = await self.provider.process_refund(
                provider_transaction_id=payment.provider_transaction_id or "",
                amount=refund_amount,
                reason=reason,
            )
        except Exception as exc:
            logger.error(f"Provider refund call raised exception: {exc}")
            raise RefundException(f"Provider communication error during refund: {exc}")

        now = datetime.utcnow()
        if not result.success:
            failed_refund = Refund(
                payment_id=payment.id,
                amount=refund_amount,
                reason=reason,
                status="failed",
                requested_by_id=requested_by_id,
            )
            self.refund_repo.create(failed_refund)
            raise RefundException(result.error_message or "Refund rejected by payment provider")

        # Step 4: ATOMIC SINGLE-TRANSACTION WRITE for all successful refund mutations
        try:
            # 1. Create refund record
            refund = Refund(
                payment_id=payment.id,
                amount=refund_amount,
                reason=reason,
                status="succeeded",
                provider_refund_id=result.refund_id,
                requested_by_id=requested_by_id,
                processed_at=now,
            )
            self.db.add(refund)

            # 2. Create transaction ledger record
            transaction = Transaction(
                payment_id=payment.id,
                invoice_id=payment.invoice_id,
                transaction_type="refund",
                amount=refund_amount,
                currency=payment.currency,
                status="succeeded",
                reference=result.refund_id,
            )
            self.db.add(transaction)

            # 3. Update payment status
            new_total_refunded = total_refunded + refund_amount
            if new_total_refunded >= payment.amount:
                payment.status = "refunded"
            else:
                payment.status = "partially_refunded"
            self.db.add(payment)

            # 4. Update invoice status where applicable
            invoice = self.invoice_repo.get_by_id(payment.invoice_id)
            if invoice:
                all_payments = self.payment_repo.get_by_invoice(invoice.id)
                total_captured = sum(
                    (p.amount for p in all_payments if p.status in (PaymentStatus.SUCCEEDED, "refunded", "partially_refunded")),
                    Decimal("0.00"),
                )
                all_refunds = []
                for p in all_payments:
                    all_refunds.extend(self.refund_repo.get_by_payment(p.id))
                total_refunded_all = sum(
                    (r.amount for r in all_refunds if r.status == "succeeded"),
                    Decimal("0.00"),
                ) + refund_amount
                net_paid = total_captured - total_refunded_all
                if net_paid <= Decimal("0.00"):
                    invoice.status = "issued"
                elif net_paid < invoice.total_amount:
                    invoice.status = "partially_paid"
                else:
                    invoice.status = "paid"
                self.db.add(invoice)

            # 5. Durable Outbox event committed atomically with refund transaction
            from app.models.outbox import OutboxEvent
            outbox_event = OutboxEvent(
                event_type="billing.refund.completed",
                aggregate_type="refund",
                aggregate_id=str(payment.id),
                payload={
                    "user_id": payment.patient_id,
                    "recipient_id": payment.patient_id,
                    "payment_id": payment.id,
                    "invoice_id": payment.invoice_id,
                    "refund_amount": str(refund_amount),
                    "currency": payment.currency,
                    "title": f"Refund Processed: {payment.currency} {refund_amount:.2f}",
                    "message": f"A refund of {payment.currency} {refund_amount:.2f} has been processed for invoice {payment.invoice_id}.",
                },
            )
            self.db.add(outbox_event)

            # Single atomic commit for all writes
            self.db.commit()
            self.db.refresh(refund)
            self.db.refresh(payment)
            if invoice:
                self.db.refresh(invoice)
            return refund
        except Exception as e:
            self.db.rollback()
            logger.error(f"Atomic refund persistence failed, rolled back: {e}")
            raise

