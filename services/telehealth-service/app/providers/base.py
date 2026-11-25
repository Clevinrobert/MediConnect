"""
Meeting Provider Abstraction for Telehealth Service.
Provides an extensible interface for video consultation backends.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Dict, Any


@dataclass
class MeetingInfo:
    room_id: str
    meeting_url: str
    status: str
    provider_metadata: Optional[str] = None


@dataclass
class ParticipantAccess:
    participant_token: str
    room_id: str
    meeting_url: str
    expires_at: datetime
    role: str


class MeetingProvider(ABC):
    """Abstract interface for video meeting backends (Mock, WebRTC, Twilio, External)."""

    @abstractmethod
    async def create_meeting(
        self,
        session_uuid: str,
        title: str,
        scheduled_start: datetime,
        scheduled_end: datetime,
    ) -> MeetingInfo:
        pass

    @abstractmethod
    async def get_meeting(self, room_id: str) -> Optional[MeetingInfo]:
        pass

    @abstractmethod
    async def generate_participant_access(
        self,
        room_id: str,
        user_id: int,
        role: str,
        ttl_minutes: int = 120,
    ) -> ParticipantAccess:
        pass

    @abstractmethod
    async def end_meeting(self, room_id: str) -> bool:
        pass

    @abstractmethod
    def verify_webhook_signature(self, signature: Optional[str], raw_body: bytes) -> bool:
        pass

