"""
Core URLs
Routing for role portals, user profiles, directories, and department management.
"""

from django.urls import path
from .views import (
    landing_view,
    patient_dashboard_view,
    doctor_dashboard_view,
    admin_dashboard_view,
    receptionist_dashboard_view,
    patient_profile_view,
    doctor_profile_view,
    receptionist_profile_view,
    doctors_directory_view,
    admin_departments_view,
)

app_name = "core"

urlpatterns = [
    path("", landing_view, name="landing"),
    path("patient/dashboard/", patient_dashboard_view, name="patient_dashboard"),
    path("doctor/dashboard/", doctor_dashboard_view, name="doctor_dashboard"),
    path("admin/dashboard/", admin_dashboard_view, name="admin_dashboard"),
    path("receptionist/dashboard/", receptionist_dashboard_view, name="receptionist_dashboard"),
    # Phase 2 Routes
    path("patient/profile/", patient_profile_view, name="patient_profile"),
    path("doctor/profile/", doctor_profile_view, name="doctor_profile"),
    path("receptionist/profile/", receptionist_profile_view, name="receptionist_profile"),
    path("doctors/", doctors_directory_view, name="doctors_directory"),
    path("admin/departments/", admin_departments_view, name="admin_departments"),
]
