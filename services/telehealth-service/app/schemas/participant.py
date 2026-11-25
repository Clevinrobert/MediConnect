"""
Pydantic Schemas for Session Participants.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class ParticipantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    user_id: int
    participant_role: str
    connection_status: str
    joined_at: Optional[datetime] = None
    left_at: Optional[datetime] = None
    created_at: datetime


class ParticipantLeaveRequest(BaseModel):
    reason: Optional[str] = Field("Normal departure", max_length=100)

