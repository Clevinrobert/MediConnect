"""
Pydantic Schemas for Internal Event Ingestion and Multi-Channel Dispatch.
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class EventIngestRequest(BaseModel):
    """
    Payload for internal microservice event ingestion (e.g. appointment booked, prescription created).
    """
    event_type: str = Field(..., max_length=64, description="Canonical event type (e.g. APPOINTMENT_BOOKED)")
    user_id: int = Field(..., description="Target user ID")
    title: Optional[str] = Field(default=None, max_length=255, description="Custom title (overrides template)")
    message: Optional[str] = Field(default=None, description="Custom message (overrides template)")
    resource_type: Optional[str] = Field(default="", max_length=64, description="Target resource type")
    resource_id: Optional[str] = Field(default="", max_length=64, description="Target resource ID")
    deduplication_key: Optional[str] = Field(default=None, max_length=255, description="Deduplication key")
    channels: Optional[List[str]] = Field(default=None, description="Explicit channels to dispatch to; defaults to user preferences")
    recipient_email: Optional[str] = Field(default=None, max_length=255, description="Recipient email destination")
    recipient_phone: Optional[str] = Field(default=None, max_length=32, description="Recipient phone destination")
    payload: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Context variables for template rendering")


class EventIngestResponse(BaseModel):
    status: str = "accepted"
    notification_id: Optional[int] = None
    deduplicated: bool = False
    dispatched_channels: List[str] = Field(default_factory=list)
    message: str = "Event accepted for delivery"

