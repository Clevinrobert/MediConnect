"""
API v1 Aggregate Router for Patient & Provider Service
Mounts all v1 clinical taxonomy and profile management endpoints.
"""

from fastapi import APIRouter
from .health import router as health_router
from .departments import router as departments_router
from .specialities import router as specialities_router
from .patients import router as patients_router
from .doctors import router as doctors_router
from .receptionists import router as receptionists_router
from .admins import router as admins_router

api_v1_router = APIRouter()

api_v1_router.include_router(health_router)
api_v1_router.include_router(departments_router)
api_v1_router.include_router(specialities_router)
api_v1_router.include_router(patients_router)
api_v1_router.include_router(doctors_router)
api_v1_router.include_router(receptionists_router)
api_v1_router.include_router(admins_router)
