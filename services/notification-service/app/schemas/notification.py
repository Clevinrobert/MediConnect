"""
Pydantic Schemas for In-App Notifications.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class NotificationBase(BaseModel):
    title: str = Field(..., max_length=255, description="Notification title")
    message: str = Field(..., description="Notification content")
    event_type: str = Field(..., max_length=64, description="Event classification")
    resource_type: Optional[str] = Field(default="", max_length=64, description="Target resource type")
    resource_id: Optional[str] = Field(default="", max_length=64, description="Target resource ID")
    deduplication_key: Optional[str] = Field(default=None, max_length=255, description="Deduplication key")


class NotificationCreate(NotificationBase):
    user_id: int = Field(..., description="Target recipient user ID")


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    message: str
    event_type: str
    resource_type: Optional[str] = ""
    resource_id: Optional[str] = ""
    is_read: bool
    created_at: datetime
    read_at: Optional[datetime] = None
    deduplication_key: Optional[str] = None


class NotificationListResponse(BaseModel):
    items: List[NotificationResponse]
    total: int
    unread_count: int
    limit: int
    offset: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class MarkReadResponse(BaseModel):
    id: int
    is_read: bool
    read_at: Optional[datetime] = None


class BulkMarkReadResponse(BaseModel):
    marked_count: int

