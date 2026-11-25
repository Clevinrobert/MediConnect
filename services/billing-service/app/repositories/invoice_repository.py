"""Repository for Invoices and Invoice Items."""

from typing import List, Optional
from datetime import datetime
from decimal import Decimal
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, func
from app.models.invoice import Invoice
from app.models.invoice_item import InvoiceItem


class InvoiceRepository:
    def __init__(self, db: Session):
        self.db = db

    def generate_invoice_number(self) -> str:
        """Generate human-readable sequential invoice number: INV-YYYY-NNNNNN."""
        year = datetime.utcnow().year
        count = self.db.execute(select(func.count(Invoice.id))).scalar() or 0
        return f"INV-{year}-{count + 1:06d}"

    def create(self, invoice: Invoice, items_data: List[dict]) -> Invoice:
        self.db.add(invoice)
        self.db.flush()

        subtotal = Decimal("0.00")
        tax_total = Decimal("0.00")

        for item_data in items_data:
            qty = Decimal(str(item_data["quantity"]))
            unit_p = Decimal(str(item_data["unit_price"]))
            tax = Decimal(str(item_data.get("tax_amount", "0.00")))
            line_tot = (qty * unit_p) + tax

            item = InvoiceItem(
                invoice_id=invoice.id,
                description=item_data["description"],
                quantity=qty,
                unit_price=unit_p,
                tax_amount=tax,
                line_total=line_tot,
            )
            self.db.add(item)
            subtotal += (qty * unit_p)
            tax_total += tax

        invoice.subtotal = subtotal
        invoice.tax_amount = tax_total
        invoice.total_amount = subtotal + tax_total - invoice.discount_amount

        # Durable Outbox Event committed in same transaction
        from app.models.outbox import OutboxEvent
        outbox_event = OutboxEvent(
            event_type="billing.invoice.issued",
            aggregate_type="invoice",
            aggregate_id=str(invoice.id or invoice.invoice_number),
            payload={
                "user_id": invoice.patient_id,
                "recipient_id": invoice.patient_id,
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "total_amount": str(invoice.total_amount),
                "currency": invoice.currency,
                "title": f"New Invoice Issued: {invoice.invoice_number}",
                "message": f"Your invoice {invoice.invoice_number} for {invoice.currency} {invoice.total_amount:.2f} is ready for review.",
            },
        )
        self.db.add(outbox_event)

        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def get_by_id(self, invoice_id: int) -> Optional[Invoice]:
        stmt = (
            select(Invoice)
            .options(selectinload(Invoice.items))
            .where(Invoice.id == invoice_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id_for_update(self, invoice_id: int) -> Optional[Invoice]:
        """Fetch invoice with row-level lock (FOR UPDATE)."""
        stmt = (
            select(Invoice)
            .options(selectinload(Invoice.items))
            .where(Invoice.id == invoice_id)
            .with_for_update()
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_uuid(self, invoice_uuid: str) -> Optional[Invoice]:
        stmt = (
            select(Invoice)
            .options(selectinload(Invoice.items))
            .where(Invoice.invoice_uuid == invoice_uuid)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_patient(self, patient_id: int, skip: int = 0, limit: int = 50) -> List[Invoice]:
        stmt = (
            select(Invoice)
            .options(selectinload(Invoice.items))
            .where(Invoice.patient_id == patient_id)
            .order_by(Invoice.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_all(self, skip: int = 0, limit: int = 50) -> List[Invoice]:
        stmt = (
            select(Invoice)
            .options(selectinload(Invoice.items))
            .order_by(Invoice.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def update_status(
        self,
        invoice: Invoice,
        status: str,
        paid_at: Optional[datetime] = None,
        commit: bool = True,
    ) -> Invoice:
        invoice.status = status
        if paid_at:
            invoice.paid_at = paid_at
        if commit:
            self.db.commit()
            self.db.refresh(invoice)
        else:
            self.db.flush()
        return invoice

