"""
Pydantic Schemas for Telehealth Sessions.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class SessionCreateRequest(BaseModel):
    appointment_id: int = Field(..., description="ID of valid, scheduled clinical appointment")
    scheduled_start_at: Optional[datetime] = Field(None, description="Optional scheduled start")
    scheduled_end_at: Optional[datetime] = Field(None, description="Optional scheduled end")


class ParticipantSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    participant_role: str
    connection_status: str
    joined_at: Optional[datetime] = None
    left_at: Optional[datetime] = None


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_uuid: str
    appointment_id: int
    patient_id: int
    doctor_id: int
    provider: str
    provider_room_id: Optional[str] = None
    meeting_url: Optional[str] = None
    status: str
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    actual_start_at: Optional[datetime] = None
    actual_end_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    created_by_id: int
    participants: List[ParticipantSummary] = Field(default_factory=list)


class SessionListResponse(BaseModel):
    items: List[SessionResponse]
    total: int
    limit: int
    offset: int


class SessionJoinResponse(BaseModel):
    session_uuid: str
    room_id: str
    meeting_url: str
    participant_token: str
    token_expires_at: datetime
    participant_role: str


class SessionCancelRequest(BaseModel):
    reason: Optional[str] = Field("Session cancelled by participant", max_length=255)

