"""
Admin Delivery Inspection and Retry API Endpoints.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import require_role
from app.core.exceptions import NotFoundException, BadRequestException
from app.models.delivery_attempt import DeliveryStatusEnum
from app.repositories.delivery_repository import DeliveryRepository
from app.repositories.notification_repository import NotificationRepository
from app.services.delivery_service import DeliveryService
from app.schemas.delivery import (
    DeliveryAttemptResponse,
    RetryNotificationRequest,
    FailedDeliveryResponse,
)

router = APIRouter(prefix="/admin", tags=["Admin Delivery"])


@router.get("/delivery-attempts", response_model=List[DeliveryAttemptResponse])
def list_delivery_attempts(
    limit: int = Query(50, ge=1, le=100),
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """List recent delivery attempts (Admin only)."""
    attempts = DeliveryRepository.get_failed_attempts(db, limit=limit)
    return attempts


@router.get("/failed-notifications", response_model=FailedDeliveryResponse)
def list_failed_notifications(
    limit: int = Query(50, ge=1, le=100),
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """List all failed and dead-letter delivery attempts (Admin only)."""
    attempts = DeliveryRepository.get_failed_attempts(db, limit=limit)
    return FailedDeliveryResponse(
        total_failed=len(attempts),
        attempts=attempts,
    )


@router.post("/notifications/{notification_id}/retry", response_model=List[DeliveryAttemptResponse])
async def retry_notification_delivery(
    notification_id: int,
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """Force retry failed delivery attempts for a notification (Admin only)."""
    notification = NotificationRepository.get_by_id(db, notification_id)
    if not notification:
        raise NotFoundException(f"Notification {notification_id} not found")

    attempts = DeliveryRepository.get_attempts_by_notification(db, notification_id)
    retried_attempts = []

    for attempt in attempts:
        if attempt.status in (DeliveryStatusEnum.FAILED.value, DeliveryStatusEnum.DEAD_LETTER.value, DeliveryStatusEnum.PENDING.value):
            # Reset retry counter for manual admin retry
            attempt.retry_count = 0
            updated = await DeliveryService.execute_retry(db=db, attempt=attempt, notification=notification)
            db.commit()
            db.refresh(updated)
            retried_attempts.append(updated)

    return retried_attempts

