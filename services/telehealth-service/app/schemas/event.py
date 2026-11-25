"""
Pydantic Schemas for Session Events and Provider Webhooks.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    event_type: str
    actor_id: int
    event_timestamp: datetime
    event_metadata: Optional[str] = None
    created_at: datetime


class WebhookEventRequest(BaseModel):
    event: str = Field(..., description="Provider event name (e.g. room_ended, participant_left)")
    room_id: str = Field(..., description="Provider room ID")
    timestamp: Optional[datetime] = None
    data: Optional[Dict[str, Any]] = Field(default_factory=dict)

