"""Custom exception classes for Billing domain."""

from fastapi import HTTPException, status


class BillingException(HTTPException):
    def __init__(self, status_code: int, detail: str):
        super().__init__(status_code=status_code, detail=detail)


class InvoiceNotFoundException(BillingException):
    def __init__(self, invoice_id: int):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice with ID {invoice_id} not found",
        )


class PaymentNotFoundException(BillingException):
    def __init__(self, payment_id: int):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Payment with ID {payment_id} not found",
        )


class PaymentProcessingException(BillingException):
    def __init__(self, detail: str):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Payment processing error: {detail}",
        )


class RefundException(BillingException):
    def __init__(self, detail: str):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund error: {detail}",
        )


class UnauthorizedAccessException(BillingException):
    def __init__(self, detail: str = "Access forbidden for this resource"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail,
        )


class IdempotencyConflictException(BillingException):
    def __init__(self, detail: str = "Idempotency key conflict: key was previously used with different request parameters"):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail,
        )


