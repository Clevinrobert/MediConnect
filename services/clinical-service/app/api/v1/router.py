"""
API v1 Router Aggregator
Combines all v1 clinical endpoints under /api/v1.
"""

from fastapi import APIRouter
from app.api.v1.consultations import router as consultations_router
from app.api.v1.prescriptions import router as prescriptions_router
from app.api.v1.patient_history import router as patient_history_router
from app.api.v1.documents import router as documents_router
from app.api.v1.audit import router as audit_router

api_v1_router = APIRouter()

api_v1_router.include_router(consultations_router)
api_v1_router.include_router(prescriptions_router)
api_v1_router.include_router(patient_history_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(audit_router)

