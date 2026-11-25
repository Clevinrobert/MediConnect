"""
Mock Meeting Provider Implementation.
Generates deterministic meeting URLs and short-lived HMAC-signed participant tokens.
Zero external network egress.
"""

import hmac
import hashlib
import time
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict
from app.core.config import settings
from app.core.logging import logger
from app.providers.base import MeetingProvider, MeetingInfo, ParticipantAccess


class MockMeetingProvider(MeetingProvider):
    """Mock video provider for local development and automated testing."""

    def __init__(self):
        self.base_url = settings.MOCK_MEETING_BASE_URL.rstrip("/")
        self.secret = settings.WEBHOOK_SECRET

    async def create_meeting(
        self,
        session_uuid: str,
        title: str,
        scheduled_start: datetime,
        scheduled_end: datetime,
    ) -> MeetingInfo:
        room_id = f"room_{session_uuid[:12]}"
        meeting_url = f"{self.base_url}/{room_id}"
        logger.info(f"[MOCK MEETING] Created room '{room_id}' for session '{session_uuid}'")
        return MeetingInfo(
            room_id=room_id,
            meeting_url=meeting_url,
            status="active",
        )

    async def get_meeting(self, room_id: str) -> Optional[MeetingInfo]:
        return MeetingInfo(
            room_id=room_id,
            meeting_url=f"{self.base_url}/{room_id}",
            status="active",
        )

    async def generate_participant_access(
        self,
        room_id: str,
        user_id: int,
        role: str,
        ttl_minutes: int = 120,
    ) -> ParticipantAccess:
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
        token_payload = f"{room_id}:{user_id}:{role}:{int(expires_at.timestamp())}"
        signature = hmac.new(
            self.secret.encode("utf-8"),
            token_payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:32]

        token = f"tok_{user_id}_{signature}"
        meeting_url = f"{self.base_url}/{room_id}?token={token}"

        logger.info(f"[MOCK MEETING] Generated participant access for user {user_id} ({role}) in room {room_id}")
        return ParticipantAccess(
            participant_token=token,
            room_id=room_id,
            meeting_url=meeting_url,
            expires_at=expires_at,
            role=role,
        )

    async def end_meeting(self, room_id: str) -> bool:
        logger.info(f"[MOCK MEETING] Meeting ended in room '{room_id}'")
        return True

    def verify_webhook_signature(self, signature: Optional[str], raw_body: bytes) -> bool:
        if not signature:
            return False
        expected = hmac.new(self.secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)

