"""
API v1 Central Router
Aggregates health, authentication, and user administration endpoints.
"""

from fastapi import APIRouter

from .health import router as health_router
from .auth import router as auth_router
from .users import router as users_router

api_v1_router = APIRouter()

# Mount sub-routers
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)

