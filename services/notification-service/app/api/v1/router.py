"""
API v1 Router aggregation.
"""

from fastapi import APIRouter
from app.api.v1.notifications import router as notifications_router
from app.api.v1.preferences import router as preferences_router
from app.api.v1.templates import router as templates_router
from app.api.v1.delivery import router as delivery_router
from app.api.v1.internal import router as internal_router

router = APIRouter()

router.include_router(notifications_router)
router.include_router(preferences_router)
router.include_router(templates_router)
router.include_router(delivery_router)
router.include_router(internal_router)

