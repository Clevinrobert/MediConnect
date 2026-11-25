"""Webhook ingestion for Payment Providers with persistent deduplication."""

import json
from decimal import Decimal
from fastapi import APIRouter, Header, HTTPException, Request, Depends, status
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.db.session import get_db
from app.core.logging import logger
from app.providers.mock_payment_provider import MockPaymentProvider
from app.providers.base import PaymentResult
from app.models.payment import Payment, PaymentStatus
from app.models.webhook_event import BillingWebhookEvent
from app.repositories.webhook_repository import WebhookRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.invoice_repository import InvoiceRepository
from app.services.payment_service import PaymentService

router = APIRouter()


@router.post("/payment")
async def payment_webhook(
    request: Request,
    x_webhook_signature: str = Header(None, alias="X-Webhook-Signature"),
    db: Session = Depends(get_db),
):
    body = await request.body()
    provider = MockPaymentProvider()

    # 1. Verify webhook signature
    if not x_webhook_signature or not provider.verify_webhook_signature(body, x_webhook_signature):
        logger.warning("Rejected payment webhook with invalid signature")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload")

    event_id = data.get("id") or data.get("event_id")
    event_type = data.get("event") or data.get("event_type")
    provider_name = data.get("provider", "mock")

    if not event_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing required event ID")

    # 2. Check for duplicate webhook event in DB
    webhook_repo = WebhookRepository(db)
    existing_event = webhook_repo.get_by_provider_and_event_id(provider_name, event_id)
    if existing_event:
        logger.info(f"Duplicate webhook received: provider={provider_name}, event_id={event_id}")
        return {"received": True, "duplicate": True, "status": existing_event.processing_status}

    # 3. Persist webhook event
    event_record = BillingWebhookEvent(
        event_id=event_id,
        provider=provider_name,
        event_type=event_type or "unknown",
        payload_json=json.dumps(data),
        processing_status="received",
    )
    webhook_repo.create(event_record)

    # 4. Process event if payment.succeeded
    if event_type == "payment.succeeded":
        payment_data = data.get("data", {})
        idempotency_key = payment_data.get("idempotency_key")
        provider_txn_id = payment_data.get("transaction_id") or payment_data.get("id")

        payment_repo = PaymentRepository(db)
        payment = None
        if idempotency_key:
            payment = payment_repo.get_by_idempotency_key(idempotency_key)
        if not payment and provider_txn_id:
            stmt = select(Payment).where(Payment.provider_transaction_id == provider_txn_id)
            payment = db.execute(stmt).scalar_one_or_none()

        if payment and payment.status != PaymentStatus.SUCCEEDED:
            # Validate webhook amount and currency together against persisted payment
            webhook_amount_val = payment_data.get("amount")
            webhook_currency_val = payment_data.get("currency")

            validation_errors = []
            if webhook_amount_val is not None:
                webhook_amount = Decimal(str(webhook_amount_val))
                if webhook_amount != payment.amount:
                    validation_errors.append(
                        f"Amount mismatch: webhook {webhook_amount} != payment {payment.amount}"
                    )

            if webhook_currency_val is not None:
                if str(webhook_currency_val).strip().upper() != payment.currency.strip().upper():
                    validation_errors.append(
                        f"Currency mismatch: webhook {webhook_currency_val} != payment {payment.currency}"
                    )

            if validation_errors:
                error_msg = "; ".join(validation_errors)
                logger.warning(f"Rejected webhook due to financial mismatch: {error_msg}")
                webhook_repo.mark_processed(
                    event_record,
                    status="failed",
                    error_message=error_msg,
                )
                return {"received": True, "error": error_msg}

            invoice_repo = InvoiceRepository(db)
            invoice = invoice_repo.get_by_id(payment.invoice_id)
            if invoice:
                service = PaymentService(db)
                payment_res = PaymentResult(
                    success=True,
                    transaction_id=provider_txn_id or payment.provider_transaction_id or "",
                )
                await service._finalize_successful_payment(payment, invoice, payment_res)

    webhook_repo.mark_processed(event_record, status="processed")
    return {"received": True, "event": event_type, "duplicate": False}
