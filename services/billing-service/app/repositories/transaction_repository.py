"""Repository for Transactions."""

from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.transaction import Transaction


class TransactionRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, transaction: Transaction, commit: bool = True) -> Transaction:
        self.db.add(transaction)
        if commit:
            self.db.commit()
            self.db.refresh(transaction)
        else:
            self.db.flush()
        return transaction

    def get_by_invoice(self, invoice_id: int) -> List[Transaction]:
        stmt = (
            select(Transaction)
            .where(Transaction.invoice_id == invoice_id)
            .order_by(Transaction.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_by_payment(self, payment_id: int) -> List[Transaction]:
        stmt = (
            select(Transaction)
            .where(Transaction.payment_id == payment_id)
            .order_by(Transaction.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

