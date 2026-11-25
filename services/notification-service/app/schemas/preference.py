"""
Pydantic Schemas for User Notification Preferences.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class PreferenceItem(BaseModel):
    channel: str = Field(..., description="Delivery channel (in_app, email, sms, whatsapp)")
    event_type: str = Field(default="*", description="Event type or '*' for channel default")
    is_enabled: bool = Field(default=True, description="Whether channel delivery is enabled")
    email_destination: Optional[str] = Field(default=None, max_length=255, description="Override email address")
    phone_destination: Optional[str] = Field(default=None, max_length=32, description="Override phone number")


class PreferenceUpdate(BaseModel):
    channel: str = Field(..., description="Delivery channel")
    event_type: str = Field(default="*", description="Event type or '*'")
    is_enabled: bool = Field(..., description="Enable or disable")
    email_destination: Optional[str] = Field(default=None, max_length=255)
    phone_destination: Optional[str] = Field(default=None, max_length=32)


class PreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    channel: str
    event_type: str
    is_enabled: bool
    email_destination: Optional[str] = None
    phone_destination: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class UserPreferencesResponse(BaseModel):
    user_id: int
    preferences: List[PreferenceResponse]

