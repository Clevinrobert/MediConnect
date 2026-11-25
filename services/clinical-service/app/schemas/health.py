"""
Health and Diagnostics Pydantic Schemas.
"""

from typing import Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Liveness probe response schema."""
    service: str = Field(default="clinical-service", description="Service identifier")
    status: str = Field(default="healthy", description="Liveness status")


class DatabaseHealthInfo(BaseModel):
    """Database probe metadata without sensitive credentials."""
    connected: bool = Field(description="Database connectivity status")
    engine: str = Field(description="Database engine type")
    host: Optional[str] = Field(default=None, description="Database host")
    port: Optional[int] = Field(default=None, description="Database port")
    database: Optional[str] = Field(default=None, description="Database name")
    error: Optional[str] = Field(default=None, description="Sanitized error description if probe failed")


class ReadinessResponse(BaseModel):
    """Readiness probe response schema."""
    service: str = Field(default="clinical-service", description="Service identifier")
    status: str = Field(description="Readiness status ('ready' or 'unhealthy')")
    database: DatabaseHealthInfo = Field(description="Database connection diagnostic")

