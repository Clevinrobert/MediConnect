"""
Transactional Outbox Dispatcher for Appointment Status Synchronization.
Delivers outbox entries to Appointment Service and manages retries and dead-lettering.
"""

from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.core.logging import logger
from app.models.outbox import AppointmentStatusSyncOutbox
from app.repositories.outbox_repository import OutboxRepository
from app.services.appointment_client import appointment_client


class OutboxDispatcher:
    """Orchestrates delivery of outbox records to Appointment Service."""

    @staticmethod
    def dispatch_record(db: Session, record: AppointmentStatusSyncOutbox) -> bool:
        """
        Dispatches a single outbox record to Appointment Service.
        Updates outbox record state within caller's or nested transaction.
        """
        res = appointment_client.sync_clinical_status(
            appointment_id=record.appointment_id,
            status=record.target_status,
            doctor_id=record.doctor_id,
            consultation_id=record.consultation_id,
        )

        is_synced = res is True or (isinstance(res, dict) and res.get("synced", False))
        if is_synced:
            OutboxRepository.mark_delivered(db, record.id)
            logger.info(
                f"Successfully synced outbox record #{record.id} for appointment {record.appointment_id} -> {record.target_status}"
            )
            return True
        else:
            err = (res.get("error") if isinstance(res, dict) else "Sync failed") or "Unknown dispatch error"
            OutboxRepository.mark_attempt_failed(db, record.id, str(err))
            logger.warning(
                f"Failed to sync outbox record #{record.id} for appointment {record.appointment_id}: {err}"
            )
            return False

    @staticmethod
    def process_pending_records(db: Session, limit: int = 50) -> Dict[str, Any]:
        """
        Scans and processes pending/retryable outbox records.
        Designed for invocation by background workers or reconciliation jobs.
        """
        records = OutboxRepository.get_pending_records(db, limit=limit)
        delivered_count = 0
        failed_count = 0

        for r in records:
            success = OutboxDispatcher.dispatch_record(db, r)
            if success:
                delivered_count += 1
            else:
                failed_count += 1

        if records:
            db.commit()

        return {
            "total_evaluated": len(records),
            "delivered": delivered_count,
            "failed": failed_count,
        }
