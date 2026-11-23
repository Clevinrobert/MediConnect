"""
Common Pydantic Schemas
Provides data transfer models and validation schemas for API endpoints.
"""

from typing import Optional, List, Dict, Any, Generic, TypeVar
from pydantic import BaseModel, EmailStr, Field

T = TypeVar("T")


class HealthResponse(BaseModel):
    status: str = Field(default="healthy", description="Application operational status")
    timestamp: str = Field(..., description="Current ISO-8601 server timestamp")
    version: str = Field(default="1.0.0", description="API version")


class DatabaseStatus(BaseModel):
    connected: bool = Field(..., description="Whether database connection succeeded")
    engine: str = Field(..., description="Database backend engine")
    host: str = Field(..., description="Database server hostname")
    port: int = Field(..., description="Database server port")
    database: str = Field(..., description="Active database schema name")
    message: str = Field(..., description="Diagnostic connection message")


class ReadinessResponse(BaseModel):
    status: str = Field(..., description="Readiness status: 'ready' or 'not_ready'")
    timestamp: str = Field(..., description="Current ISO-8601 server timestamp")
    database: DatabaseStatus


class UserProfileResponse(BaseModel):
    id: int = Field(..., description="User unique identifier")
    username: str = Field(..., description="Unique username")
    email: EmailStr = Field(..., description="User email address")
    phone: Optional[str] = Field(None, description="Contact phone number")
    is_active: bool = Field(..., description="Account active status")
    is_verified: bool = Field(..., description="Account verification status")
    roles: List[str] = Field(default_factory=list, description="Assigned hospital roles")


class LoginRequest(BaseModel):
    username: str = Field(..., description="Username or registered email")
    password: str = Field(..., description="Account password")


class TokenResponse(BaseModel):
    token: str = Field(..., description="Signed authentication token")
    token_type: str = Field(default="Bearer", description="Token type")
    expires_in: int = Field(default=86400, description="Token lifetime in seconds")
    user: UserProfileResponse


class ApiResponseEnvelope(BaseModel, Generic[T]):
    success: bool = True
    message: str = "Operation completed successfully"
    data: Optional[T] = None
    error: Optional[Dict[str, Any]] = None
    meta: Optional[Dict[str, Any]] = None

