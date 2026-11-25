"""Business logic for Payment processing with pre-registration, idempotency, and reconciliation."""

import uuid
from typing import Optional
from datetime import datetime
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.payment import Payment, PaymentStatus
from app.models.invoice import Invoice
from app.models.transaction import Transaction
from app.repositories.invoice_repository import InvoiceRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.transaction_repository import TransactionRepository
from app.providers.base import BasePaymentProvider, PaymentResult
from app.providers.mock_payment_provider import MockPaymentProvider
from app.services.notification_client import NotificationServiceClient
from app.core.exceptions import (
    InvoiceNotFoundException,
    PaymentProcessingException,
    IdempotencyConflictException,
    UnauthorizedAccessException,
)
from app.core.logging import logger


class PaymentService:
    def __init__(
        self,
        db: Session,
        payment_provider: Optional[BasePaymentProvider] = None,
        notification_client: Optional[NotificationServiceClient] = None,
    ):
        self.db = db
        self.invoice_repo = InvoiceRepository(db)
        self.payment_repo = PaymentRepository(db)
        self.transaction_repo = TransactionRepository(db)
        self.provider = payment_provider or MockPaymentProvider()
        self.notification_client = notification_client or NotificationServiceClient()

    async def process_payment(
        self,
        invoice_id: int,
        amount: Decimal,
        payment_method: str = "credit_card",
        payment_token: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        currency: Optional[str] = None,
        current_user: Optional[object] = None,
    ) -> Payment:
        # Step 1: Validate invoice existence, ownership, and amount
        invoice = self.invoice_repo.get_by_id(invoice_id)
        if not invoice:
            raise InvoiceNotFoundException(invoice_id)

        # Enforce patient authorization before checking or evaluating any idempotency key
        if current_user and getattr(current_user, "is_patient", False) and invoice.patient_id != current_user.id:
            raise UnauthorizedAccessException("Cannot pay for an invoice belonging to another patient")

        if amount <= Decimal("0.00"):
            raise PaymentProcessingException("Payment amount must be greater than zero")

        if currency and currency.strip():
            if currency.strip().upper() != invoice.currency.upper():
                raise IdempotencyConflictException(
                    f"Payment currency '{currency}' does not match invoice currency '{invoice.currency}'"
                )

        # Step 2: Resolve stable operation identity
        payment = None
        if idempotency_key and idempotency_key.strip():
            idempotency_key = idempotency_key.strip()
            payment = self.payment_repo.get_by_idempotency_key(idempotency_key)
        else:
            inflight = self.payment_repo.get_inflight_payment(invoice_id, amount)
            if inflight and inflight.idempotency_key:
                idempotency_key = inflight.idempotency_key
                payment = inflight
            else:
                # Deterministic operation key scoped to invoice ID, current paid balance, amount, and failed attempts
                existing_payments = self.payment_repo.get_by_invoice(invoice.id)
                total_paid = sum(
                    (p.amount for p in existing_payments if p.status == PaymentStatus.SUCCEEDED),
                    Decimal("0.00"),
                )
                failed_count = sum(1 for p in existing_payments if p.status == PaymentStatus.FAILED)
                idempotency_key = (
                    f"srv_inv_{invoice.id}_bal_{total_paid:.2f}_amt_{amount:.2f}_att_{failed_count}"
                )
                payment = self.payment_repo.get_by_idempotency_key(idempotency_key)

        # Step 3: Idempotency recovery check for existing operation
        if payment:
            # Strict parameter and ownership validation: reject cross-invoice, cross-user, or mismatched amount reuse
            if payment.invoice_id != invoice.id:
                raise IdempotencyConflictException(
                    f"Idempotency key '{idempotency_key}' conflict: key was previously used for a different invoice"
                )
            if payment.patient_id != invoice.patient_id:
                raise IdempotencyConflictException(
                    f"Idempotency key '{idempotency_key}' conflict: key belongs to another patient"
                )
            if current_user and getattr(current_user, "is_patient", False) and payment.patient_id != current_user.id:
                raise IdempotencyConflictException(
                    f"Idempotency key '{idempotency_key}' conflict: key belongs to another patient"
                )
            if payment.amount != amount:
                raise IdempotencyConflictException(
                    f"Idempotency key '{idempotency_key}' conflict: requested amount ({amount}) does not match original payment amount ({payment.amount})"
                )
            if currency and payment.currency.upper() != currency.strip().upper():
                raise IdempotencyConflictException(
                    f"Idempotency key '{idempotency_key}' conflict: currency mismatch"
                )

            # If already finalized as succeeded, return immediately without re-charging
            if payment.status == PaymentStatus.SUCCEEDED:
                return payment
            # If previously marked failed, reject duplicate replay
            if payment.status == PaymentStatus.FAILED:
                raise PaymentProcessingException("A payment with this idempotency key has already failed")

            # If pending, processing, or requires_reconciliation, attempt provider reconciliation
            status_res = await self.provider.get_payment_status(
                provider_transaction_id=payment.provider_transaction_id,
                idempotency_key=idempotency_key,
            )
            if status_res and status_res.success:
                return await self._finalize_successful_payment(payment, invoice, status_res)
            elif status_res and not status_res.success:
                self.payment_repo.update_status(payment, PaymentStatus.FAILED)
                raise PaymentProcessingException(status_res.error_message or "Payment declined")

        # Step 4: Invoice state check (for genuinely new payment operations)
        if invoice.status in ("paid", "void"):
            # Check if this request is an idempotent replay of an already-succeeded payment
            existing_payments = self.payment_repo.get_by_invoice(invoice.id)
            matching_succeeded = [
                p for p in existing_payments
                if p.amount == amount and p.status == PaymentStatus.SUCCEEDED
            ]
            if matching_succeeded:
                return matching_succeeded[0]
            raise PaymentProcessingException(f"Invoice {invoice_id} is already {invoice.status}")

        # Step 4: Pre-registration of payment intent BEFORE calling provider
        if not payment:
            payment = Payment(
                invoice_id=invoice.id,
                patient_id=invoice.patient_id,
                provider="mock",
                amount=amount,
                currency=invoice.currency,
                status=PaymentStatus.PENDING,
                payment_method=payment_method,
                idempotency_key=idempotency_key,
            )
            try:
                payment = self.payment_repo.create(payment)
            except IntegrityError:
                # Concurrent request won the race and created payment intent with same idempotency_key
                self.db.rollback()
                payment = self.payment_repo.get_by_idempotency_key(idempotency_key)
                if not payment:
                    raise PaymentProcessingException("Database conflict while registering payment intent")

                # Revalidate ownership and request parameters on recovered concurrent intent
                if payment.invoice_id != invoice.id or payment.patient_id != invoice.patient_id or payment.amount != amount:
                    raise IdempotencyConflictException(
                        "Concurrent idempotency key conflict: key was registered for a different operation"
                    )
                if currency and payment.currency.upper() != currency.strip().upper():
                    raise IdempotencyConflictException(
                        "Concurrent idempotency key conflict: currency mismatch"
                    )
                if current_user and getattr(current_user, "is_patient", False) and payment.patient_id != current_user.id:
                    raise IdempotencyConflictException(
                        "Concurrent idempotency key conflict: key belongs to another patient"
                    )

                # If the concurrent request already succeeded, return immediately
                if payment.status == PaymentStatus.SUCCEEDED:
                    return payment
                if payment.status == PaymentStatus.FAILED:
                    raise PaymentProcessingException("A payment with this idempotency key has already failed")

                # If concurrent request already triggered the provider charge, reconcile
                status_res = await self.provider.get_payment_status(
                    provider_transaction_id=payment.provider_transaction_id,
                    idempotency_key=idempotency_key,
                )
                if status_res and status_res.success:
                    return await self._finalize_successful_payment(payment, invoice, status_res)

                # Return the existing payment intent in flight without raising 500
                return payment

        # Step 5: Transition to PROCESSING and commit before provider call
        self.payment_repo.update_status(payment, PaymentStatus.PROCESSING)

        # Step 6: Execute payment charge via provider
        try:
            result = await self.provider.process_payment(
                amount=amount,
                currency=invoice.currency,
                payment_method=payment_method,
                payment_token=payment_token,
                idempotency_key=idempotency_key,
            )
        except Exception as exc:
            logger.error(f"Provider call raised exception: {exc}")
            self.payment_repo.update_status(payment, PaymentStatus.REQUIRES_RECONCILIATION)
            raise PaymentProcessingException(f"Payment communication error: {str(exc)}. Marked for reconciliation.")

        # Step 7: Handle provider outcome
        if not result.success:
            self.payment_repo.update_status(payment, PaymentStatus.FAILED)
            try:
                from app.models.outbox import OutboxEvent
                outbox_event = OutboxEvent(
                    event_type="billing.payment.failed",
                    aggregate_type="payment",
                    aggregate_id=str(payment.id),
                    payload={
                        "user_id": invoice.patient_id,
                        "recipient_id": invoice.patient_id,
                        "invoice_id": invoice.id,
                        "invoice_number": invoice.invoice_number,
                        "payment_id": payment.id,
                        "amount": str(payment.amount),
                        "currency": payment.currency,
                        "title": f"Payment Declined: {invoice.invoice_number}",
                        "message": f"Payment for invoice {invoice.invoice_number} was declined: {result.error_message}",
                    },
                )
                self.db.add(outbox_event)
                self.db.commit()
            except Exception as outbox_err:
                self.db.rollback()
                logger.warning(f"Failed to record outbox event for declined payment: {outbox_err}")
            raise PaymentProcessingException(result.error_message or "Payment was declined")

        # Step 8: Finalize successful payment atomically
        return await self._finalize_successful_payment(payment, invoice, result)

    async def _finalize_successful_payment(
        self,
        payment: Payment,
        invoice: Invoice,
        result: PaymentResult,
    ) -> Payment:
        """
        Finalize payment, create transaction history record, and update invoice balance/status
        in a SINGLE atomic database transaction. On any exception, all writes are rolled back.
        """
        now = datetime.utcnow()
        try:
            # 1. Update payment status & provider transaction reference
            payment.status = PaymentStatus.SUCCEEDED
            payment.provider_transaction_id = result.transaction_id
            payment.completed_at = now
            self.db.add(payment)

            # 2. Record transaction ledger entry if not already present
            existing_txns = self.transaction_repo.get_by_payment(payment.id)
            if not existing_txns:
                transaction = Transaction(
                    payment_id=payment.id,
                    invoice_id=invoice.id,
                    transaction_type="charge",
                    amount=payment.amount,
                    currency=payment.currency,
                    status="succeeded",
                    reference=result.transaction_id,
                )
                self.db.add(transaction)

            # 3. Update invoice status based on total paid
            successful_payments = [
                p.amount
                for p in self.payment_repo.get_by_invoice(invoice.id)
                if p.id != payment.id and p.status == PaymentStatus.SUCCEEDED
            ]
            total_paid = sum(successful_payments, Decimal("0.00")) + payment.amount

            if total_paid >= invoice.total_amount:
                invoice.status = "paid"
                invoice.paid_at = now
            elif total_paid > Decimal("0.00"):
                invoice.status = "partially_paid"
            self.db.add(invoice)

            # 4. Durable Outbox event committed atomically with business transaction
            from app.models.outbox import OutboxEvent
            outbox_event = OutboxEvent(
                event_type="billing.payment.succeeded",
                aggregate_type="payment",
                aggregate_id=str(payment.id),
                payload={
                    "user_id": invoice.patient_id,
                    "recipient_id": invoice.patient_id,
                    "invoice_id": invoice.id,
                    "invoice_number": invoice.invoice_number,
                    "payment_id": payment.id,
                    "amount": str(payment.amount),
                    "currency": payment.currency,
                    "title": f"Payment Receipt: {invoice.invoice_number}",
                    "message": f"Thank you! Payment of {invoice.currency} {payment.amount:.2f} for invoice {invoice.invoice_number} was successfully received.",
                },
            )
            self.db.add(outbox_event)

            # ATOMIC COMMIT FOR ALL ENTITIES INCLUDING OUTBOX
            self.db.commit()
            self.db.refresh(payment)
            self.db.refresh(invoice)
        except Exception as e:
            self.db.rollback()
            logger.error(f"Atomic finalization of payment failed, rolled back: {e}")
            raise

        # 4. Dispatch receipt notification non-blockingly outside transaction
        try:
            await self.notification_client.send_receipt_notification(
                recipient_id=invoice.patient_id,
                invoice_number=invoice.invoice_number,
                amount_paid=payment.amount,
                currency=invoice.currency,
            )
        except Exception as e:
            logger.warning(f"Failed to dispatch receipt notification: {e}")

        return payment
