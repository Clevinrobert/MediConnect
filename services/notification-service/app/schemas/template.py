"""
Pydantic Schemas for Notification Templates.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class TemplateBase(BaseModel):
    name: str = Field(..., max_length=100, description="Unique template name")
    event_type: str = Field(..., max_length=64, description="Event classification")
    channel: str = Field(default="in_app", max_length=32, description="Channel (in_app, email, sms, whatsapp)")
    subject_template: Optional[str] = Field(default=None, max_length=255, description="Subject template")
    body_template: str = Field(..., description="Message template with {var} place holders")
    is_active: bool = Field(default=True, description="Template status")


class TemplateCreate(TemplateBase):
    pass


class TemplateUpdate(BaseModel):
    subject_template: Optional[str] = Field(default=None, max_length=255)
    body_template: Optional[str] = None
    is_active: Optional[bool] = None


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    event_type: str
    channel: str
    subject_template: Optional[str] = None
    body_template: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TemplateRenderRequest(BaseModel):
    template_name: str
    context: Dict[str, Any] = Field(default_factory=dict)


class TemplateRenderResponse(BaseModel):
    subject: Optional[str] = None
    body: str

