"""
Repository for Notification Preferences.
"""

from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import select, update
from app.models.preference import NotificationPreference


class PreferenceRepository:
    """Repository operations for Notification Preferences."""

    @staticmethod
    def get_user_preferences(db: Session, user_id: int) -> List[NotificationPreference]:
        stmt = (
            select(NotificationPreference)
            .where(NotificationPreference.user_id == user_id)
            .order_by(NotificationPreference.channel.asc(), NotificationPreference.event_type.asc())
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_user_channel_preference(
        db: Session, user_id: int, channel: str, event_type: str = "*"
    ) -> Optional[NotificationPreference]:
        # First check specific event type preference
        if event_type != "*":
            stmt_specific = select(NotificationPreference).where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.channel == channel,
                NotificationPreference.event_type == event_type,
            )
            pref = db.execute(stmt_specific).scalars().first()
            if pref:
                return pref

        # Fallback to wildcard channel preference
        stmt_wildcard = select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.channel == channel,
            NotificationPreference.event_type == "*",
        )
        return db.execute(stmt_wildcard).scalars().first()

    @staticmethod
    def upsert_preference(
        db: Session,
        user_id: int,
        channel: str,
        is_enabled: bool,
        event_type: str = "*",
        email_destination: Optional[str] = None,
        phone_destination: Optional[str] = None,
    ) -> NotificationPreference:
        stmt = select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.channel == channel,
            NotificationPreference.event_type == event_type,
        )
        pref = db.execute(stmt).scalars().first()

        if pref:
            pref.is_enabled = is_enabled
            if email_destination is not None:
                pref.email_destination = email_destination
            if phone_destination is not None:
                pref.phone_destination = phone_destination
            db.flush()
            db.refresh(pref)
            return pref

        pref = NotificationPreference(
            user_id=user_id,
            channel=channel,
            event_type=event_type,
            is_enabled=is_enabled,
            email_destination=email_destination,
            phone_destination=phone_destination,
        )
        db.add(pref)
        db.flush()
        db.refresh(pref)
        return pref

