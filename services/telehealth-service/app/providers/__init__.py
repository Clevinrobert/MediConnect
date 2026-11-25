"""
Provider factory for Telehealth Service.
"""

from typing import Dict
from app.core.config import settings
from app.providers.base import MeetingProvider, MeetingInfo, ParticipantAccess
from app.providers.mock_provider import MockMeetingProvider

_provider_instance: MeetingProvider = None


def get_meeting_provider() -> MeetingProvider:
    global _provider_instance
    if _provider_instance is None:
        _provider_instance = MockMeetingProvider()
    return _provider_instance


__all__ = [
    "MeetingProvider",
    "MeetingInfo",
    "ParticipantAccess",
    "MockMeetingProvider",
    "get_meeting_provider",
]

