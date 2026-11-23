"""
Data Transfer Objects & Schemas
Pydantic v2 validation models for Identity Service API requests and responses.
"""

from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field


# -----------------------------------------------------------------------------
# Common / Health Schemas
# -----------------------------------------------------------------------------
class DatabaseStatus(BaseModel):
    connected: bool
    engine: str = "MySQL"
    host: str = "127.0.0.1"
    port: int = 3306
    database: str = "mediconnect"
    message: str = "Connection established"


class HealthResponse(BaseModel):
    status: str = "healthy"
    timestamp: str
    service: str = "identity-service"
    version: str = "1.0.0"


class ReadinessResponse(BaseModel):
    status: str
    timestamp: str
    service: str = "identity-service"
    database: DatabaseStatus


# -----------------------------------------------------------------------------
# Authentication Schemas
# -----------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(..., description="Username or registered email address")
    password: str = Field(..., description="Plaintext account password")


class UserProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    phone: Optional[str] = None
    is_active: bool
    is_verified: bool
    roles: List[str] = []


class TokenResponse(BaseModel):
    token: str
    token_type: str = "Bearer"
    expires_in: int = 86400
    user: UserProfileResponse


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)
    phone: Optional[str] = None


# -----------------------------------------------------------------------------
# Administration Schemas
# -----------------------------------------------------------------------------
class AdminUserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)
    roles: List[str] = Field(..., min_length=1)
    phone: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False


class AdminUserUpdateRequest(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    roles: Optional[List[str]] = None
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None


class StatusToggleRequest(BaseModel):
    is_active: bool

