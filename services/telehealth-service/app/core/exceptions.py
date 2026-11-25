"""
Custom Exceptions and Handlers for Telehealth Service.
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class TelehealthServiceException(Exception):
    """Base exception for Telehealth Service."""
    def __init__(self, message: str, status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NotFoundException(TelehealthServiceException):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND)


class ForbiddenException(TelehealthServiceException):
    def __init__(self, message: str = "Access forbidden"):
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN)


class UnauthorizedException(TelehealthServiceException):
    def __init__(self, message: str = "Unauthorized"):
        super().__init__(message, status_code=status.HTTP_401_UNAUTHORIZED)


class BadRequestException(TelehealthServiceException):
    def __init__(self, message: str = "Bad request"):
        super().__init__(message, status_code=status.HTTP_400_BAD_REQUEST)


class ConflictException(TelehealthServiceException):
    def __init__(self, message: str = "Resource conflict"):
        super().__init__(message, status_code=status.HTTP_409_CONFLICT)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(TelehealthServiceException)
    async def telehealth_exception_handler(request: Request, exc: TelehealthServiceException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_type": exc.__class__.__name__},
        )

