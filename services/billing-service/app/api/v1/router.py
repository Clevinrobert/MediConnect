"""V1 API Router package."""

from fastapi import APIRouter
from app.api.v1.invoices import router as invoices_router
from app.api.v1.payments import router as payments_router
from app.api.v1.refunds import router as refunds_router
from app.api.v1.transactions import router as transactions_router
from app.api.v1.webhooks import router as webhooks_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(invoices_router, prefix="/invoices", tags=["Invoices"])
api_v1_router.include_router(payments_router, prefix="/payments", tags=["Payments"])
api_v1_router.include_router(refunds_router, prefix="/refunds", tags=["Refunds"])
api_v1_router.include_router(transactions_router, prefix="/transactions", tags=["Transactions"])
api_v1_router.include_router(webhooks_router, prefix="/webhooks", tags=["Webhooks"])

