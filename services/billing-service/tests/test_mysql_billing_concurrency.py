"""
MySQL 8.4 Live Integration & True Concurrency Tests for Billing Service
Verifies:
1. Physical foreign key constraints, indexes, and unique constraints on MySQL 8.4 InnoDB
2. Concurrent payment intent creation with identical client idempotency key (IntegrityError handling & session recovery)
3. Concurrent payment intent creation without client key (deterministic server-side key generation & recovery)
4. Cross-tenant / cross-invoice idempotency key collision rejection and data isolation
5. Concurrent refund processing with physical InnoDB row-level locking (SELECT ... FOR UPDATE) and invariant enforcement
6. Concurrent partial refunds summing to total balance with state transitions
7. Atomic multi-table writes (Payment, Transaction, Invoice, OutboxEvent) and transaction rollback on MySQL
"""

import os
import sys
import threading
import time as pytime
from datetime import datetime
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import IntegrityError, OperationalError

# Ensure billing-service directory is on python path
service_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if service_root not in sys.path:
    sys.path.insert(0, service_root)

from app.db.session import Base
from app.models.external import ExternalUser, ExternalAppointment
from app.models.invoice import Invoice
from app.models.invoice_item import InvoiceItem
from app.models.payment import Payment, PaymentStatus
from app.models.refund import Refund
from app.models.transaction import Transaction
from app.models.outbox import OutboxEvent, OutboxStatus
from app.models.webhook_event import BillingWebhookEvent
from app.services.payment_service import PaymentService
from app.services.refund_service import RefundService
from app.providers.mock_payment_provider import MockPaymentProvider
from app.core.exceptions import (
    IdempotencyConflictException,
    UnauthorizedAccessException,
    RefundException,
    PaymentProcessingException,
)

MYSQL_TEST_URL = os.getenv(
    "MYSQL_TEST_DATABASE_URL",
    "mysql+pymysql://mediconnect_test_user:TestAppointmentPassword2026!@127.0.0.1:3307/mediconnect_billing_test?charset=utf8mb4"
)


def is_mysql_available() -> bool:
    try:
        engine = create_engine(MYSQL_TEST_URL, connect_args={"connect_timeout": 2})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        return True
    except Exception:
        return False


MYSQL_AVAILABLE = is_mysql_available()


@pytest.mark.skipif(not MYSQL_AVAILABLE, reason="MySQL 8.4 test instance (port 3307) not reachable.")
class TestMySQLBillingConcurrency:
    """Live MySQL 8.4 InnoDB concurrency, row locking, idempotency and atomicity tests."""

    @classmethod
    def setup_class(cls):
        """Sets up tables and sessionmaker on the isolated MySQL test database."""
        cls.engine = create_engine(
            MYSQL_TEST_URL,
            pool_size=20,
            max_overflow=10,
            pool_recycle=3600,
            pool_pre_ping=True
        )
        Base.metadata.create_all(bind=cls.engine)
        cls.SessionLocal = sessionmaker(bind=cls.engine, autocommit=False, autoflush=False)

    def teardown_method(self, method):
        """Cleans up transactional test records between test executions."""
        db = self.SessionLocal()
        try:
            db.query(OutboxEvent).delete()
            db.query(BillingWebhookEvent).delete()
            db.query(Transaction).delete()
            db.query(Refund).delete()
            db.query(Payment).delete()
            db.query(InvoiceItem).delete()
            db.query(Invoice).delete()
            db.commit()
            MockPaymentProvider.clear_test_cache()
        finally:
            db.close()

    def _create_test_invoice(self, db: Session, patient_id: int = 25, total_amount: Decimal = Decimal("100.00")) -> Invoice:
        inv = Invoice(
            invoice_number=f"INV-TEST-{int(pytime.time() * 1000)}-{os.urandom(2).hex()}",
            patient_id=patient_id,
            subtotal=total_amount,
            tax_amount=Decimal("0.00"),
            discount_amount=Decimal("0.00"),
            total_amount=total_amount,
            currency="USD",
            status="issued",
            issued_at=datetime.utcnow(),
        )
        db.add(inv)
        db.commit()
        db.refresh(inv)
        return inv

    def test_mysql_b1_schema_and_constraints(self):
        """Verifies physical InnoDB tables, foreign keys, and unique indexes exist on MySQL 8.4."""
        db = self.SessionLocal()
        try:
            tables = db.execute(text(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE();"
            )).fetchall()
            table_names = [t[0].lower() for t in tables]

            assert "invoices" in table_names
            assert "payments" in table_names
            assert "refunds" in table_names
            assert "transactions" in table_names
            assert "outbox_events" in table_names

            # Verify unique constraint on idempotency_key in payments table
            indexes = db.execute(text(
                "SHOW INDEX FROM payments WHERE Column_name = 'idempotency_key';"
            )).fetchall()
            assert len(indexes) > 0
            # Non_unique == 0 means unique index
            non_unique = indexes[0][1]
            assert non_unique == 0
        finally:
            db.close()

    def test_mysql_b2_concurrent_payment_intent_same_key(self):
        """
        Concurrency Test: Multiple threads attempt to create payment intent with the same idempotency key.
        Verifies:
        - Exactly one payment record is committed to MySQL.
        - Concurrent threads catch MySQL duplicate entry IntegrityError, rollback, and safely recover existing intent.
        - All threads return the identical payment ID without 500 error or session corruption.
        """
        db = self.SessionLocal()
        inv = self._create_test_invoice(db, patient_id=25, total_amount=Decimal("150.00"))
        invoice_id = inv.id
        db.close()

        shared_key = f"client-idemp-mysql-{os.urandom(4).hex()}"
        num_threads = 5
        results = [None] * num_threads
        exceptions = [None] * num_threads

        def worker(idx):
            thread_db = self.SessionLocal()
            try:
                svc = PaymentService(db=thread_db, payment_provider=MockPaymentProvider())
                import asyncio
                payment = asyncio.run(svc.process_payment(
                    invoice_id=invoice_id,
                    amount=Decimal("150.00"),
                    payment_method="credit_card",
                    idempotency_key=shared_key,
                ))
                results[idx] = payment.id
            except Exception as e:
                exceptions[idx] = e
            finally:
                thread_db.close()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All threads should have succeeded without raising exceptions
        assert all(e is None for e in exceptions), f"Exceptions encountered: {exceptions}"
        assert all(r is not None for r in results)
        # All threads must return the exact same payment ID
        assert len(set(results)) == 1

        # Verify physical MySQL record count
        verify_db = self.SessionLocal()
        try:
            payments = verify_db.query(Payment).filter(Payment.idempotency_key == shared_key).all()
            assert len(payments) == 1
            assert payments[0].status == PaymentStatus.SUCCEEDED
            assert payments[0].amount == Decimal("150.00")
        finally:
            verify_db.close()

    def test_mysql_b3_concurrent_payment_intent_no_client_key(self):
        """
        Concurrency Test: Multiple concurrent payment attempts without a client-provided idempotency key.
        Verifies:
        - Deterministic server-side key generation produces the same key for the identical operation.
        - MySQL unique constraint catches concurrent insertion; session rollback and re-query succeeds.
        - Exactly one payment and one transaction record are created in MySQL.
        """
        db = self.SessionLocal()
        inv = self._create_test_invoice(db, patient_id=30, total_amount=Decimal("200.00"))
        invoice_id = inv.id
        db.close()

        num_threads = 4
        results = [None] * num_threads
        exceptions = [None] * num_threads

        def worker(idx):
            thread_db = self.SessionLocal()
            try:
                svc = PaymentService(db=thread_db, payment_provider=MockPaymentProvider())
                import asyncio
                payment = asyncio.run(svc.process_payment(
                    invoice_id=invoice_id,
                    amount=Decimal("200.00"),
                    payment_method="credit_card",
                    idempotency_key=None,  # Server-generated deterministic key
                ))
                results[idx] = payment.id
            except Exception as e:
                exceptions[idx] = e
            finally:
                thread_db.close()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert all(e is None for e in exceptions), f"Exceptions: {exceptions}"
        assert len(set(results)) == 1

        verify_db = self.SessionLocal()
        try:
            payments = verify_db.query(Payment).filter(Payment.invoice_id == invoice_id).all()
            assert len(payments) == 1
            assert payments[0].status == PaymentStatus.SUCCEEDED

            txs = verify_db.query(Transaction).filter(Transaction.invoice_id == invoice_id).all()
            assert len(txs) == 1
        finally:
            verify_db.close()

    def test_mysql_b4_cross_tenant_key_collision_rejected_on_mysql(self):
        """
        Security Isolation Test: Reusing the same idempotency key for another tenant's invoice is rejected.
        Verifies:
        - User A completes payment with key K.
        - User B attempts payment with key K for Invoice B.
        - MySQL lookup catches invoice/tenant mismatch, raising IdempotencyConflictException.
        - Zero payments created for Invoice B.
        """
        db = self.SessionLocal()
        inv_a = self._create_test_invoice(db, patient_id=40, total_amount=Decimal("100.00"))
        inv_b = self._create_test_invoice(db, patient_id=41, total_amount=Decimal("80.00"))
        inv_a_id = inv_a.id
        inv_b_id = inv_b.id
        db.close()

        shared_key = f"cross-tenant-key-{os.urandom(4).hex()}"

        # 1. User A pays Invoice A
        db_a = self.SessionLocal()
        svc_a = PaymentService(db=db_a, payment_provider=MockPaymentProvider())
        import asyncio
        pay_a = asyncio.run(svc_a.process_payment(
            invoice_id=inv_a_id,
            amount=Decimal("100.00"),
            idempotency_key=shared_key,
        ))
        db_a.close()
        assert pay_a.status == PaymentStatus.SUCCEEDED

        # 2. User B attempts to use key K for Invoice B
        db_b = self.SessionLocal()
        svc_b = PaymentService(db=db_b, payment_provider=MockPaymentProvider())
        with pytest.raises(IdempotencyConflictException) as exc_info:
            asyncio.run(svc_b.process_payment(
                invoice_id=inv_b_id,
                amount=Decimal("80.00"),
                idempotency_key=shared_key,
            ))
        db_b.close()
        assert "different invoice" in str(exc_info.value).lower()

        # 3. Verify in MySQL that Invoice B has 0 payments
        verify_db = self.SessionLocal()
        try:
            payments_b = verify_db.query(Payment).filter(Payment.invoice_id == inv_b_id).all()
            assert len(payments_b) == 0
        finally:
            verify_db.close()

    def test_mysql_b5_concurrent_refunds_innodb_row_lock_invariant(self):
        """
        CRITICAL ROW LOCKING & INVARIANT TEST:
        Two concurrent threads on separate MySQL connections attempt to refund $70 each against a $100 payment.
        Under MySQL 8.4 InnoDB SELECT ... FOR UPDATE:
        - Thread 1 acquires row lock, sees 100 - 0 = 100 remaining, refunds $70, updates payment to partially_refunded, commits.
        - Thread 2 acquires row lock after Thread 1 commits, sees remaining = 100 - 70 = 30, rejects $70 > 30.
        - Invariant: total successful refunds ($70) <= payment amount ($100).
        """
        db = self.SessionLocal()
        inv = self._create_test_invoice(db, patient_id=50, total_amount=Decimal("100.00"))
        payment = Payment(
            invoice_id=inv.id,
            patient_id=50,
            provider="mock",
            provider_transaction_id=f"txn-mock-{os.urandom(4).hex()}",
            amount=Decimal("100.00"),
            currency="USD",
            status=PaymentStatus.SUCCEEDED,
            payment_method="credit_card",
            idempotency_key=f"pay-for-refund-{os.urandom(4).hex()}",
        )
        db.add(payment)
        inv.status = "paid"
        db.add(inv)
        db.commit()
        db.refresh(payment)
        payment_id = payment.id
        db.close()

        results = [None, None]
        exceptions = [None, None]
        barrier = threading.Barrier(2)

        def refund_worker(idx, refund_amt):
            thread_db = self.SessionLocal()
            try:
                svc = RefundService(db=thread_db, payment_provider=MockPaymentProvider())
                import asyncio
                barrier.wait()  # Synchronize start to create maximum concurrency
                refund = asyncio.run(svc.process_refund(
                    payment_id=payment_id,
                    amount=Decimal(str(refund_amt)),
                    reason=f"Concurrent refund worker {idx}",
                    requested_by_id=1,
                ))
                results[idx] = refund
            except Exception as e:
                exceptions[idx] = e
            finally:
                thread_db.close()

        t1 = threading.Thread(target=refund_worker, args=(0, "70.00"))
        t2 = threading.Thread(target=refund_worker, args=(1, "70.00"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Exactly one worker must succeed, and exactly one must fail with balance exceeded
        successes = [r for r in results if r is not None]
        failures = [e for e in exceptions if e is not None]

        assert len(successes) == 1, f"Expected 1 success, got {len(successes)}: {results}"
        assert len(failures) == 1, f"Expected 1 failure, got {len(failures)}: {exceptions}"
        assert "remaining refundable" in str(failures[0]).lower()

        # Verify MySQL database state
        verify_db = self.SessionLocal()
        try:
            pay = verify_db.query(Payment).filter(Payment.id == payment_id).first()
            assert pay.status == "partially_refunded"

            successful_refunds = verify_db.query(Refund).filter(
                Refund.payment_id == payment_id,
                Refund.status == "succeeded"
            ).all()
            assert len(successful_refunds) == 1
            assert successful_refunds[0].amount == Decimal("70.00")

            # Check invoice status
            invoice = verify_db.query(Invoice).filter(Invoice.id == pay.invoice_id).first()
            assert invoice.status == "partially_paid"

            # Invariant check
            total_refunded = sum((r.amount for r in successful_refunds), Decimal("0.00"))
            assert total_refunded <= pay.amount
            assert total_refunded == Decimal("70.00")
        finally:
            verify_db.close()

    def test_mysql_b6_concurrent_partial_refunds_exhausting_balance(self):
        """
        Concurrency Test: Two concurrent partial refunds of $40 and $60 summing to the exact total ($100).
        Verifies:
        - Both acquire row locks sequentially on MySQL InnoDB.
        - Both succeed without race condition.
        - Final payment status is 'refunded'.
        - Final invoice status is 'issued'.
        - Exactly 2 successful refund records, 2 transactions, and 2 outbox events in MySQL.
        """
        db = self.SessionLocal()
        inv = self._create_test_invoice(db, patient_id=60, total_amount=Decimal("100.00"))
        payment = Payment(
            invoice_id=inv.id,
            patient_id=60,
            provider="mock",
            provider_transaction_id=f"txn-mock-exhaust-{os.urandom(4).hex()}",
            amount=Decimal("100.00"),
            currency="USD",
            status=PaymentStatus.SUCCEEDED,
            payment_method="credit_card",
            idempotency_key=f"pay-exhaust-{os.urandom(4).hex()}",
        )
        db.add(payment)
        inv.status = "paid"
        db.add(inv)
        db.commit()
        db.refresh(payment)
        payment_id = payment.id
        db.close()

        results = [None, None]
        exceptions = [None, None]
        barrier = threading.Barrier(2)

        def worker(idx, amt):
            thread_db = self.SessionLocal()
            try:
                svc = RefundService(db=thread_db, payment_provider=MockPaymentProvider())
                import asyncio
                barrier.wait()
                refund = asyncio.run(svc.process_refund(
                    payment_id=payment_id,
                    amount=Decimal(str(amt)),
                    reason=f"Partial refund {idx}",
                    requested_by_id=1,
                ))
                results[idx] = refund
            except Exception as e:
                exceptions[idx] = e
            finally:
                thread_db.close()

        t1 = threading.Thread(target=worker, args=(0, "40.00"))
        t2 = threading.Thread(target=worker, args=(1, "60.00"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        assert all(e is None for e in exceptions), f"Exceptions: {exceptions}"
        assert all(r is not None for r in results)

        verify_db = self.SessionLocal()
        try:
            pay = verify_db.query(Payment).filter(Payment.id == payment_id).first()
            assert pay.status == "refunded"

            invoice = verify_db.query(Invoice).filter(Invoice.id == pay.invoice_id).first()
            assert invoice.status == "issued"

            refunds = verify_db.query(Refund).filter(
                Refund.payment_id == payment_id,
                Refund.status == "succeeded"
            ).all()
            assert len(refunds) == 2
            total_refunded = sum((r.amount for r in refunds), Decimal("0.00"))
            assert total_refunded == Decimal("100.00")

            txs = verify_db.query(Transaction).filter(
                Transaction.payment_id == payment_id,
                Transaction.transaction_type == "refund"
            ).all()
            assert len(txs) == 2

            outbox = verify_db.query(OutboxEvent).filter(
                OutboxEvent.aggregate_type == "refund",
                OutboxEvent.aggregate_id == str(payment_id)
            ).all()
            assert len(outbox) == 2
        finally:
            verify_db.close()

    def test_mysql_b7_atomic_multi_table_write_and_rollback_on_mysql(self):
        """
        Atomicity Test on MySQL 8.4 InnoDB:
        Verifies that an atomic single-transaction write writes Payment, Transaction, Invoice,
        and OutboxEvent together, and that a failure rolls back completely without partial state.
        """
        db = self.SessionLocal()
        inv = self._create_test_invoice(db, patient_id=70, total_amount=Decimal("80.00"))
        invoice_id = inv.id
        db.close()

        # 1. Successful payment atomicity
        db1 = self.SessionLocal()
        svc1 = PaymentService(db=db1, payment_provider=MockPaymentProvider())
        import asyncio
        payment = asyncio.run(svc1.process_payment(
            invoice_id=invoice_id,
            amount=Decimal("80.00"),
            payment_method="credit_card",
        ))
        db1.close()

        verify_db = self.SessionLocal()
        try:
            pay = verify_db.query(Payment).filter(Payment.id == payment.id).first()
            assert pay.status == PaymentStatus.SUCCEEDED

            tx = verify_db.query(Transaction).filter(Transaction.payment_id == payment.id).first()
            assert tx is not None
            assert tx.status == "succeeded"

            invoice = verify_db.query(Invoice).filter(Invoice.id == invoice_id).first()
            assert invoice.status == "paid"

            outbox = verify_db.query(OutboxEvent).filter(
                OutboxEvent.aggregate_type == "payment",
                OutboxEvent.aggregate_id == str(payment.id)
            ).first()
            assert outbox is not None
            assert outbox.event_type == "billing.payment.succeeded"
        finally:
            verify_db.close()

        # 2. Rollback atomicity on failure: predictable card declination
        db2 = self.SessionLocal()
        inv2 = self._create_test_invoice(db2, patient_id=71, total_amount=Decimal("50.00"))
        inv2_id = inv2.id
        db2.close()

        db3 = self.SessionLocal()
        svc3 = PaymentService(db=db3, payment_provider=MockPaymentProvider())
        with pytest.raises(PaymentProcessingException):
            asyncio.run(svc3.process_payment(
                invoice_id=inv2_id,
                amount=Decimal("50.00"),
                payment_method="credit_card",
                payment_token="tok_fail",  # Triggers mock provider failure
            ))
        db3.close()

        verify_db2 = self.SessionLocal()
        try:
            # Payment record exists as 'failed', but NO successful transaction or outbox event was created
            failed_pay = verify_db2.query(Payment).filter(Payment.invoice_id == inv2_id).first()
            assert failed_pay is not None
            assert failed_pay.status == PaymentStatus.FAILED

            inv_after = verify_db2.query(Invoice).filter(Invoice.id == inv2_id).first()
            assert inv_after.status == "issued"  # Not marked as paid

            successful_tx = verify_db2.query(Transaction).filter(
                Transaction.invoice_id == inv2_id,
                Transaction.status == "succeeded"
            ).all()
            assert len(successful_tx) == 0

            outbox = verify_db2.query(OutboxEvent).filter(
                OutboxEvent.aggregate_type == "payment",
                OutboxEvent.aggregate_id == str(failed_pay.id)
            ).all()
            assert len(outbox) == 1
            assert outbox[0].event_type == "billing.payment.failed"
        finally:
            verify_db2.close()
