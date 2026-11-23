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
from .admin_users import router as admin_users_router
from .admin_doctors import router as admin_doctors_router
from .admin_schedules import router as admin_schedules_router
from .admin_appointments import router as admin_appointments_router
from .consultations import router as consultations_router
from .prescriptions import router as prescriptions_router
from .notifications import router as notifications_router
from .reports import router as reports_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(departments_router)
api_router.include_router(doctors_router)
api_router.include_router(patients_router)
api_router.include_router(schedules_router)
api_router.include_router(availability_router)
api_router.include_router(appointments_router)
api_router.include_router(admin_users_router)
api_router.include_router(admin_doctors_router)
api_router.include_router(admin_schedules_router)
api_router.include_router(admin_appointments_router)
api_router.include_router(consultations_router)
api_router.include_router(prescriptions_router)
api_router.include_router(notifications_router)
api_router.include_router(reports_router)
