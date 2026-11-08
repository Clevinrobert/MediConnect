"""
FastAPI Core Exceptions & Handlers
Standardized HTTP error handling and custom domain exceptions.
"""

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from shared.utils.responses import format_error_response


class MediConnectAPIException(Exception):
    """Base exception for all MediConnect custom API exceptions."""
    def __init__(self, message: str, code: str = "INTERNAL_SERVER_ERROR", status_code: int = 500, details: any = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class ResourceNotFoundException(MediConnectAPIException):
    def __init__(self, message: str = "Resource not found", details: any = None):
        super().__init__(message=message, code="NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND, details=details)


class UnauthorizedException(MediConnectAPIException):
    def __init__(self, message: str = "Authentication required", details: any = None):
        super().__init__(message=message, code="UNAUTHORIZED", status_code=status.HTTP_401_UNAUTHORIZED, details=details)


class ForbiddenException(MediConnectAPIException):
    def __init__(self, message: str = "Insufficient permissions", details: any = None):
        super().__init__(message=message, code="FORBIDDEN", status_code=status.HTTP_403_FORBIDDEN, details=details)


def register_exception_handlers(app):
    """Registers unified JSON exception handlers on the FastAPI instance."""

    @app.exception_handler(MediConnectAPIException)
    async def mediconnect_exception_handler(request: Request, exc: MediConnectAPIException):
        payload = format_error_response(message=exc.message, code=exc.code, details=exc.details)
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        code = "HTTP_ERROR"
        if exc.status_code == 401:
            code = "UNAUTHORIZED"
        elif exc.status_code == 403:
            code = "FORBIDDEN"
        elif exc.status_code == 404:
            code = "NOT_FOUND"
        payload = format_error_response(message=str(exc.detail), code=code)
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        details = []
        for error in exc.errors():
            details.append({
                "loc": " -> ".join([str(x) for x in error.get("loc", [])]),
                "msg": error.get("msg"),
                "type": error.get("type"),
            })
        payload = format_error_response(
            message="Request validation failed. Please check input fields.",
            code="VALIDATION_ERROR",
            details=details
        )
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=payload)

