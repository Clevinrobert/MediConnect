"""
API v1 Consolidated Router for Appointment Service
"""

from fastapi import APIRouter
from .appointments import router as appointments_router
from .availability import router as availability_router
from .schedules import router as schedules_router
from .admin_appointments import router as admin_appointments_router
from .admin_schedules import router as admin_schedules_router
from .internal_appointments import router as internal_appointments_router

api_router = APIRouter()

api_router.include_router(appointments_router)
api_router.include_router(availability_router)
api_router.include_router(schedules_router, prefix="/doctors/me")
api_router.include_router(schedules_router, prefix="/doctor")
api_router.include_router(admin_appointments_router)
api_router.include_router(admin_schedules_router)
api_router.include_router(internal_appointments_router)

