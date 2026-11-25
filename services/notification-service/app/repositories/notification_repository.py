"""
Repository for Notifications data access.
"""

from datetime import datetime, timezone
from typing import Optional, List, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import select, func, update, delete
from app.models.notification import Notification


class NotificationRepository:
    """Repository operations for Notification entity."""

    @staticmethod
    def get_by_id(db: Session, notification_id: int) -> Optional[Notification]:
        return db.get(Notification, notification_id)

    @staticmethod
    def get_by_deduplication(
        db: Session, user_id: int, deduplication_key: str
    ) -> Optional[Notification]:
        stmt = select(Notification).where(
            Notification.user_id == user_id,
            Notification.deduplication_key == deduplication_key,
        )
        return db.execute(stmt).scalars().first()

    @staticmethod
    def create(db: Session, notification: Notification) -> Notification:
        db.add(notification)
        db.flush()
        db.refresh(notification)
        return notification

    @staticmethod
    def list_by_user(
        db: Session,
        user_id: int,
        is_read: Optional[bool] = None,
        event_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[Notification], int]:
        stmt = select(Notification).where(Notification.user_id == user_id)
        count_stmt = select(func.count(Notification.id)).where(Notification.user_id == user_id)

        if is_read is not None:
            stmt = stmt.where(Notification.is_read == is_read)
            count_stmt = count_stmt.where(Notification.is_read == is_read)

        if event_type:
            stmt = stmt.where(Notification.event_type == event_type)
            count_stmt = count_stmt.where(Notification.event_type == event_type)

        total = db.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(Notification.created_at.desc()).offset(offset).limit(limit)
        items = list(db.execute(stmt).scalars().all())

        return items, total

    @staticmethod
    def count_unread_by_user(db: Session, user_id: int) -> int:
        stmt = select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        return db.execute(stmt).scalar() or 0

    @staticmethod
    def mark_as_read(
        db: Session, notification_id: int, user_id: int
    ) -> Optional[Notification]:
        notification = db.get(Notification, notification_id)
        if not notification or notification.user_id != user_id:
            return None

        if not notification.is_read:
            notification.is_read = True
            notification.read_at = datetime.now(timezone.utc)
            db.flush()
            db.refresh(notification)

        return notification

    @staticmethod
    def mark_all_as_read(db: Session, user_id: int) -> int:
        now = datetime.now(timezone.utc)
        stmt = (
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=now)
        )
        result = db.execute(stmt)
        db.flush()
        return result.rowcount

    @staticmethod
    def delete(db: Session, notification_id: int, user_id: int) -> bool:
        notification = db.get(Notification, notification_id)
        if not notification or notification.user_id != user_id:
            return False

        db.delete(notification)
        db.flush()
        return True

