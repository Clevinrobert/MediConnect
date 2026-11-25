"""
Multi-Channel Delivery Orchestration Service.
Dispatches notifications through configured providers, records attempts, and schedules retries.
Enforces recipient masking in logs.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.notification import Notification
from app.models.delivery_attempt import NotificationDeliveryAttempt, DeliveryStatusEnum
from app.repositories.delivery_repository import DeliveryRepository
from app.services.preference_service import PreferenceService
from app.services.providers import get_provider, CHANNEL_IN_APP, SUPPORTED_CHANNELS
from app.core.logging import mask_destination

logger = logging.getLogger(__name__)

# Base exponential backoff intervals in seconds: 2^retry * 30 (30s, 60s, 120s)
BACKOFF_BASE_SECONDS = 30


class DeliveryService:
    """Manages dispatch and tracking of delivery attempts across channels."""

    @classmethod
    async def dispatch_channel(
        cls,
        db: Session,
        notification: Notification,
        channel: str,
        recipient: str,
    ) -> NotificationDeliveryAttempt:
        """
        Execute delivery attempt for a single channel.
        Records delivery attempt in database.
        """
        attempt = NotificationDeliveryAttempt(
            notification_id=notification.id,
            channel=channel,
            recipient=recipient,
            status=DeliveryStatusEnum.SENDING.value,
            retry_count=0,
            max_retries=3,
        )
        attempt = DeliveryRepository.create_attempt(db, attempt)
        masked_to = mask_destination(recipient)

        try:
            provider = get_provider(channel)
            result = await provider.send(
                recipient=recipient,
                title=notification.title,
                message=notification.message,
            )

            if result.success:
                attempt = DeliveryRepository.update_status(
                    db,
                    attempt_id=attempt.id,
                    status=DeliveryStatusEnum.SENT.value,
                    provider_message_id=result.provider_message_id,
                    response_payload=result.response_payload,
                )
                logger.info(
                    f"Delivered notification {notification.id} via {channel} to {masked_to} (msg_id: {result.provider_message_id})"
                )
            else:
                next_retry = datetime.now(timezone.utc) + timedelta(seconds=BACKOFF_BASE_SECONDS)
                attempt = DeliveryRepository.update_status(
                    db,
                    attempt_id=attempt.id,
                    status=DeliveryStatusEnum.PENDING.value,
                    error_message=result.error_message,
                    response_payload=result.response_payload,
                    next_retry_at=next_retry,
                    increment_retry=True,
                )
                logger.warning(
                    f"Delivery attempt failed for notification {notification.id} via {channel} to {masked_to}. Scheduled retry at {next_retry}"
                )
        except Exception as exc:
            logger.error(
                f"Unexpected exception delivering notification {notification.id} via {channel} to {masked_to}: {type(exc).__name__}"
            )
            next_retry = datetime.now(timezone.utc) + timedelta(seconds=BACKOFF_BASE_SECONDS)
            attempt = DeliveryRepository.update_status(
                db,
                attempt_id=attempt.id,
                status=DeliveryStatusEnum.PENDING.value,
                error_message=str(exc),
                next_retry_at=next_retry,
                increment_retry=True,
            )

        return attempt

    @classmethod
    async def execute_retry(
        cls,
        db: Session,
        attempt: NotificationDeliveryAttempt,
        notification: Notification,
    ) -> NotificationDeliveryAttempt:
        """
        Retry a previously failed or pending delivery attempt with exponential backoff.
        """
        masked_to = mask_destination(attempt.recipient)

        if attempt.retry_count >= attempt.max_retries:
            attempt = DeliveryRepository.update_status(
                db,
                attempt_id=attempt.id,
                status=DeliveryStatusEnum.DEAD_LETTER.value,
                error_message=f"Exhausted maximum {attempt.max_retries} retries: {attempt.error_message}",
            )
            logger.error(
                f"Delivery attempt {attempt.id} to {masked_to} moved to DEAD_LETTER (retries exhausted)"
            )
            return attempt

        try:
            provider = get_provider(attempt.channel)
            result = await provider.send(
                recipient=attempt.recipient,
                title=notification.title,
                message=notification.message,
            )

            if result.success:
                attempt = DeliveryRepository.update_status(
                    db,
                    attempt_id=attempt.id,
                    status=DeliveryStatusEnum.SENT.value,
                    provider_message_id=result.provider_message_id,
                    response_payload=result.response_payload,
                )
                logger.info(
                    f"Retry succeeded for attempt {attempt.id} via {attempt.channel} to {masked_to}"
                )
            else:
                new_retry_count = attempt.retry_count + 1
                if new_retry_count >= attempt.max_retries:
                    status = DeliveryStatusEnum.DEAD_LETTER.value
                    next_retry = None
                else:
                    status = DeliveryStatusEnum.PENDING.value
                    backoff_delay = BACKOFF_BASE_SECONDS * (2 ** new_retry_count)
                    next_retry = datetime.now(timezone.utc) + timedelta(seconds=backoff_delay)

                attempt = DeliveryRepository.update_status(
                    db,
                    attempt_id=attempt.id,
                    status=status,
                    error_message=result.error_message,
                    response_payload=result.response_payload,
                    next_retry_at=next_retry,
                    increment_retry=True,
                )
        except Exception as exc:
            new_retry_count = attempt.retry_count + 1
            if new_retry_count >= attempt.max_retries:
                status = DeliveryStatusEnum.DEAD_LETTER.value
                next_retry = None
            else:
                status = DeliveryStatusEnum.PENDING.value
                backoff_delay = BACKOFF_BASE_SECONDS * (2 ** new_retry_count)
                next_retry = datetime.now(timezone.utc) + timedelta(seconds=backoff_delay)

            attempt = DeliveryRepository.update_status(
                db,
                attempt_id=attempt.id,
                status=status,
                error_message=str(exc),
                next_retry_at=next_retry,
                increment_retry=True,
            )

        return attempt
