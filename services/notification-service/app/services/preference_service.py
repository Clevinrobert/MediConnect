"""
User Preference Evaluation and Resolution Service.
Determines whether a notification channel is enabled for a user and resolves destination addresses.
"""

import logging
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from app.repositories.preference_repository import PreferenceRepository
from app.services.providers.base import (
    CHANNEL_IN_APP,
    CHANNEL_EMAIL,
    CHANNEL_SMS,
    CHANNEL_WHATSAPP,
)

logger = logging.getLogger(__name__)


class PreferenceService:
    """Evaluates channel opt-in status and determines target recipient destinations."""

    @staticmethod
    def is_channel_enabled(
        db: Session,
        user_id: int,
        channel: str,
        event_type: str = "*",
    ) -> bool:
        """
        Determine whether delivery via a specific channel is enabled.
        Rule:
        - in_app: Always enabled by default.
        - email: Enabled by default unless explicitly disabled.
        - sms: Enabled by default unless explicitly disabled.
        - whatsapp: Disabled by default unless explicitly opted in.
        """
        pref = PreferenceRepository.get_user_channel_preference(
            db, user_id=user_id, channel=channel, event_type=event_type
        )

        if pref is not None:
            return pref.is_enabled

        # Default fallback policies
        if channel == CHANNEL_IN_APP:
            return True
        elif channel == CHANNEL_EMAIL:
            return True
        elif channel == CHANNEL_SMS:
            return True
        elif channel == CHANNEL_WHATSAPP:
            return False  # Opt-in required for WhatsApp
        return False

    @staticmethod
    def resolve_destination(
        db: Session,
        user_id: int,
        channel: str,
        explicit_destination: Optional[str] = None,
        event_type: str = "*",
    ) -> Optional[str]:
        """
        Resolve destination address (email, phone, or user_id) for the given channel.
        Priority:
        1. Explicitly provided destination in request
        2. Configured destination in user preference record
        3. String user_id for in_app
        """
        if explicit_destination:
            return explicit_destination

        if channel == CHANNEL_IN_APP:
            return str(user_id)

        pref = PreferenceRepository.get_user_channel_preference(
            db, user_id=user_id, channel=channel, event_type=event_type
        )

        if pref:
            if channel == CHANNEL_EMAIL and pref.email_destination:
                return pref.email_destination
            if channel in (CHANNEL_SMS, CHANNEL_WHATSAPP) and pref.phone_destination:
                return pref.phone_destination

        return None

