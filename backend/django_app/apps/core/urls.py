"""
Core URLs
"""

from django.urls import path
from .views import (
    landing_view,
    patient_dashboard_view,
    doctor_dashboard_view,
    admin_dashboard_view,
    receptionist_dashboard_view
)

app_name = "core"

urlpatterns = [
    path("", landing_view, name="landing"),
    path("patient/dashboard/", patient_dashboard_view, name="patient_dashboard"),
    path("doctor/dashboard/", doctor_dashboard_view, name="doctor_dashboard"),
    path("admin/dashboard/", admin_dashboard_view, name="admin_dashboard"),
    path("receptionist/dashboard/", receptionist_dashboard_view, name="receptionist_dashboard"),
]

