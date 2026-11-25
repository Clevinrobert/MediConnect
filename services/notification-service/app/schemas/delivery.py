"""
Pydantic Schemas for Notification Delivery and Attempts.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class DeliveryAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    notification_id: int
    channel: str
    recipient: str
    status: str
    provider: Optional[str] = None
    provider_message_id: Optional[str] = None
    retry_count: int
    max_retries: int
    next_retry_at: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class RetryNotificationRequest(BaseModel):
    notification_id: int = Field(..., description="ID of notification to retry")
    channel: Optional[str] = Field(default=None, description="Optional channel filter to retry")


class FailedDeliveryResponse(BaseModel):
    total_failed: int
    attempts: List[DeliveryAttemptResponse]

