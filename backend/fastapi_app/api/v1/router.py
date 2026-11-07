"""
API v1 Router Registration
Aggregates health, authentication, clinical departments, doctors, patient profiles,
doctor schedules, slot availability, and appointment booking engines.
"""

from fastapi import APIRouter
from .health import router as health_router
from .auth import router as auth_router
from .departments import router as departments_router
from .doctors import router as doctors_router
from .patients import router as patients_router
from .schedules import router as schedules_router
from .availability import router as availability_router
from .appointments import router as appointments_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(departments_router)
api_router.include_router(doctors_router)
api_router.include_router(patients_router)
api_router.include_router(schedules_router)
api_router.include_router(availability_router)
api_router.include_router(appointments_router)
