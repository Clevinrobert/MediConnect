"""
Standard Response Formatting
Provides a unified response envelope structure across REST APIs and shared services.
"""

from typing import Any, Optional, Dict
from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Any] = None


class StandardResponse(BaseModel):
    success: bool = True
    message: str = "Operation completed successfully"
    data: Optional[Any] = None
    error: Optional[ErrorDetail] = None
    meta: Optional[Dict[str, Any]] = None


def format_success_response(data: Any = None, message: str = "Operation completed successfully", meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Generates a standard JSON-compatible dictionary envelope for successful operations."""
    return {
        "success": True,
        "message": message,
        "data": data,
        "error": None,
        "meta": meta or {}
    }


def format_error_response(message: str, code: str = "BAD_REQUEST", details: Any = None) -> Dict[str, Any]:
    """Generates a standard JSON-compatible dictionary envelope for error states."""
    return {
        "success": False,
        "message": message,
        "data": None,
        "error": {
            "code": code,
            "message": message,
            "details": details
        },
        "meta": {}
    }

