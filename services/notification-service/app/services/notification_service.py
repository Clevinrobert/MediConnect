"""
Core Notification Business Service.
Orchestrates notification creation, in-app CRUD, deduplication, and internal event triggers.
Hardened with concurrent duplicate race condition protection.
"""

import logging
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.notification import Notification
from app.repositories.notification_repository import NotificationRepository
from app.services.template_service import TemplateService
from app.services.preference_service import PreferenceService
from app.services.delivery_service import DeliveryService
from app.services.providers import CHANNEL_IN_APP, SUPPORTED_CHANNELS

logger = logging.getLogger(__name__)


class NotificationService:
    """Core domain service for Notifications."""

    @classmethod
    async def create_notification(
        cls,
        db: Session,
        user_id: int,
        event_type: str,
        title: Optional[str] = None,
        message: Optional[str] = None,
        resource_type: Optional[str] = "",
        resource_id: Optional[str] = "",
        deduplication_key: Optional[str] = None,
        channels: Optional[List[str]] = None,
        recipient_email: Optional[str] = None,
        recipient_phone: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Notification, bool, List[str]]:
        """
        Create a notification with deduplication check, template rendering, and channel dispatch.
        Protected against concurrent unique constraint collisions on deduplication_key.
        Returns (notification, was_deduplicated, dispatched_channels).
        """
        payload = payload or {}

        # 1. First-pass deduplication check
        if deduplication_key:
            existing = NotificationRepository.get_by_deduplication(
                db, user_id=user_id, deduplication_key=deduplication_key
            )
            if existing:
                logger.info(
                    f"Deduplicated notification for user {user_id} with key '{deduplication_key}'"
                )
                return existing, True, []

        # 2. Template rendering if title or message is missing
        if not title or not message:
            rendered_subject, rendered_body = TemplateService.render(
                db=db,
                event_type=event_type,
                channel=CHANNEL_IN_APP,
                context=payload,
            )
            title = title or rendered_subject or f"Update: {event_type}"
            message = message or rendered_body

        # 3. Persist notification record with concurrency collision fallback
        notification = Notification(
            user_id=user_id,
            title=title,
            message=message,
            event_type=event_type,
            resource_type=resource_type or "",
            resource_id=resource_id or "",
            deduplication_key=deduplication_key,
        )

        try:
            notification = NotificationRepository.create(db, notification)
        except IntegrityError:
            # Concurrent race condition collision on unique_user_deduplication_key
            db.rollback()
            if deduplication_key:
                existing = NotificationRepository.get_by_deduplication(
                    db, user_id=user_id, deduplication_key=deduplication_key
                )
                if existing:
                    logger.info(
                        f"Resolved concurrent collision: Deduplicated notification for user {user_id} with key '{deduplication_key}'"
                    )
                    return existing, True, []
            raise

        # 4. Determine target delivery channels
        target_channels = channels if channels is not None else [CHANNEL_IN_APP]
        dispatched_channels: List[str] = []

        for ch in target_channels:
            if ch not in SUPPORTED_CHANNELS:
                logger.warning(f"Skipping unsupported channel '{ch}'")
                continue

            if not PreferenceService.is_channel_enabled(db, user_id=user_id, channel=ch, event_type=event_type):
                logger.debug(f"Channel '{ch}' is disabled for user {user_id} on event '{event_type}'")
                continue

            # Resolve recipient address
            explicit_dest = recipient_email if ch == "email" else (recipient_phone if ch in ("sms", "whatsapp") else None)
            recipient = PreferenceService.resolve_destination(
                db,
                user_id=user_id,
                channel=ch,
                explicit_destination=explicit_dest,
                event_type=event_type,
            )

            if not recipient:
                logger.info(f"No destination address available for user {user_id} on channel '{ch}'")
                continue

            # Dispatch
            await DeliveryService.dispatch_channel(
                db=db,
                notification=notification,
                channel=ch,
                recipient=recipient,
            )
            dispatched_channels.append(ch)

        db.commit()
        db.refresh(notification)
        return notification, False, dispatched_channels

    @staticmethod
    def get_notification(db: Session, notification_id: int) -> Optional[Notification]:
        return NotificationRepository.get_by_id(db, notification_id)

    @staticmethod
    def list_user_notifications(
        db: Session,
        user_id: int,
        is_read: Optional[bool] = None,
        event_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[Notification], int, int]:
        """Returns (items, total, unread_count)."""
        items, total = NotificationRepository.list_by_user(
            db, user_id=user_id, is_read=is_read, event_type=event_type, limit=limit, offset=offset
        )
        unread_count = NotificationRepository.count_unread_by_user(db, user_id=user_id)
        return items, total, unread_count

    @staticmethod
    def get_unread_count(db: Session, user_id: int) -> int:
        return NotificationRepository.count_unread_by_user(db, user_id=user_id)

    @staticmethod
    def mark_as_read(db: Session, notification_id: int, user_id: int) -> Optional[Notification]:
        notif = NotificationRepository.mark_as_read(db, notification_id=notification_id, user_id=user_id)
        if notif:
            db.commit()
            db.refresh(notif)
        return notif

    @staticmethod
    def mark_all_as_read(db: Session, user_id: int) -> int:
        count = NotificationRepository.mark_all_as_read(db, user_id=user_id)
        db.commit()
        return count

    @staticmethod
    def delete_notification(db: Session, notification_id: int, user_id: int) -> bool:
        success = NotificationRepository.delete(db, notification_id=notification_id, user_id=user_id)
        if success:
            db.commit()
        return success
