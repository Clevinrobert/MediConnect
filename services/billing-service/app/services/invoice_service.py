"""Business logic for Invoice management."""

from typing import List, Optional
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.orm import Session
from app.models.invoice import Invoice
from app.repositories.invoice_repository import InvoiceRepository
from app.services.appointment_client import AppointmentServiceClient
from app.services.notification_client import NotificationServiceClient
from app.core.exceptions import InvoiceNotFoundException, BillingException
from app.core.logging import logger


class InvoiceService:
    def __init__(
        self,
        db: Session,
        appointment_client: Optional[AppointmentServiceClient] = None,
        notification_client: Optional[NotificationServiceClient] = None,
    ):
        self.db = db
        self.repo = InvoiceRepository(db)
        self.appointment_client = appointment_client or AppointmentServiceClient()
        self.notification_client = notification_client or NotificationServiceClient()

    async def create_invoice(
        self,
        patient_id: int,
        appointment_id: Optional[int],
        currency: str,
        items: List[dict],
        due_at: Optional[datetime] = None,
    ) -> Invoice:
        # Validate appointment if provided
        if appointment_id:
            appt = await self.appointment_client.get_appointment(appointment_id)
            if appt and appt.get("patient_id") != patient_id:
                raise BillingException(
                    status_code=400,
                    detail=f"Appointment {appointment_id} does not belong to patient {patient_id}",
                )

        invoice_number = self.repo.generate_invoice_number()
        invoice = Invoice(
            invoice_number=invoice_number,
            patient_id=patient_id,
            appointment_id=appointment_id,
            currency=currency,
            status="issued",
            issued_at=datetime.utcnow(),
            due_at=due_at,
        )

        created_invoice = self.repo.create(invoice, items)

        # Notify recipient non-blockingly
        try:
            await self.notification_client.send_invoice_notification(
                recipient_id=patient_id,
                invoice_number=created_invoice.invoice_number,
                total_amount=created_invoice.total_amount,
                currency=created_invoice.currency,
            )
        except Exception as e:
            logger.warning(f"Failed to send invoice notification: {e}")

        return created_invoice

    def get_invoice(self, invoice_id: int) -> Invoice:
        invoice = self.repo.get_by_id(invoice_id)
        if not invoice:
            raise InvoiceNotFoundException(invoice_id)
        return invoice

    def get_patient_invoices(self, patient_id: int, skip: int = 0, limit: int = 50) -> List[Invoice]:
        return self.repo.get_by_patient(patient_id, skip=skip, limit=limit)

    def list_all_invoices(self, skip: int = 0, limit: int = 50) -> List[Invoice]:
        return self.repo.get_all(skip=skip, limit=limit)

