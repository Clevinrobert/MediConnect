"""
Background Delivery Worker for Notification Retries and Dispatch.
Polls pending delivery attempts with atomic job claiming and zombie crash recovery.
"""

import asyncio
import logging
from typing import Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import SessionLocal
from app.repositories.delivery_repository import DeliveryRepository
from app.repositories.notification_repository import NotificationRepository
from app.services.delivery_service import DeliveryService

logger = logging.getLogger(__name__)

_stop_event = asyncio.Event()
_worker_task: Optional[asyncio.Task] = None


async def run_worker_batch(db: Session, batch_size: int = 50) -> int:
    """
    Execute a single pass over pending delivery attempts.
    1. Recovers any zombie attempts stuck in 'sending' due to process crashes.
    2. Atomically claims pending attempts so concurrent workers cannot collide.
    3. Retries delivery and commits state.
    Returns the count of processed attempts.
    """
    # 1. Crash recovery: recover zombie jobs stuck in 'sending'
    recovered = DeliveryRepository.recover_zombie_sending_attempts(db, max_age_seconds=300)
    if recovered > 0:
        db.commit()
        logger.info(f"[WORKER] Recovered {recovered} zombie attempts from crashed runs")

    # 2. Fetch candidates
    pending = DeliveryRepository.get_pending_attempts(db, limit=batch_size)
    if not pending:
        return 0

    logger.debug(f"[WORKER] Found {len(pending)} pending delivery attempts to process")
    processed_count = 0

    for attempt in pending:
        # 3. Atomic claim check: ensure another worker hasn't claimed it
        claimed = DeliveryRepository.claim_attempt_atomically(db, attempt.id)
        if not claimed:
            logger.debug(f"[WORKER] Attempt {attempt.id} already claimed by peer worker; skipping")
            continue
        db.commit()

        notification = NotificationRepository.get_by_id(db, attempt.notification_id)
        if not notification:
            logger.warning(
                f"[WORKER] Attempt {attempt.id} references missing notification {attempt.notification_id}; skipping"
            )
            continue

        try:
            await DeliveryService.execute_retry(db=db, attempt=attempt, notification=notification)
            db.commit()
            processed_count += 1
        except Exception as exc:
            db.rollback()
            logger.error(f"[WORKER] Error processing attempt {attempt.id}: {type(exc).__name__}")

    return processed_count


async def delivery_worker_loop() -> None:
    """
    Continuous asyncio polling loop for background delivery retries.
    Runs until _stop_event is set.
    """
    logger.info(
        f"[WORKER] Starting notification delivery worker (interval={settings.WORKER_POLL_INTERVAL_SECONDS}s, batch={settings.WORKER_BATCH_SIZE})"
    )

    while not _stop_event.is_set():
        try:
            with SessionLocal() as db:
                processed = await run_worker_batch(db, batch_size=settings.WORKER_BATCH_SIZE)
                if processed > 0:
                    logger.info(f"[WORKER] Processed {processed} delivery attempts in batch")
        except Exception as exc:
            logger.error(f"[WORKER] Exception in delivery worker loop: {type(exc).__name__}")

        try:
            await asyncio.wait_for(
                _stop_event.wait(),
                timeout=float(settings.WORKER_POLL_INTERVAL_SECONDS),
            )
        except asyncio.TimeoutError:
            pass  # Expected timeout when continuing polling loop

    logger.info("[WORKER] Delivery worker stopped gracefully")


def start_worker() -> Optional[asyncio.Task]:
    """Start background worker task if enabled and not testing."""
    global _worker_task, _stop_event
    if not settings.WORKER_ENABLED or settings.IS_TESTING:
        logger.info("[WORKER] Background worker disabled or in test mode; not starting")
        return None

    _stop_event.clear()
    _worker_task = asyncio.create_task(delivery_worker_loop())
    return _worker_task


async def stop_worker() -> None:
    """Gracefully signal and await delivery worker termination."""
    global _worker_task, _stop_event
    if _worker_task and not _worker_task.done():
        logger.info("[WORKER] Signaling delivery worker to stop...")
        _stop_event.set()
        try:
            await asyncio.wait_for(_worker_task, timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("[WORKER] Worker did not stop within 5s, cancelling task")
            _worker_task.cancel()
        except asyncio.CancelledError:
            pass
        _worker_task = None
