"""
Telehealth Service API v1 Router Aggregation.
"""

from fastapi import APIRouter
from app.api.v1.sessions import router as sessions_router
from app.api.v1.webhooks import router as webhooks_router

router = APIRouter()
router.include_router(sessions_router)
router.include_router(webhooks_router)

