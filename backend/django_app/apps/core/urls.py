"""
Core URLs
Routing for role portals, user profiles, directories, department management,
doctor availability schedules, and patient appointment booking.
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
    doctor_schedule_view,
    patient_appointments_view,
    patient_book_appointment_view,
    patient_appointments_manage_view,
    receptionist_appointments_view,
    receptionist_appointments_manage_view,
    admin_appointments_view,
    doctor_consultation_workspace_view,
    patient_history_view,
    patient_consultation_detail_view,
    patient_prescriptions_view,
    patient_prescription_download_view,
    doctor_prescription_download_view,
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
    # Phase 3 Scheduling & Appointment Routes
    path("doctor/schedule/", doctor_schedule_view, name="doctor_schedule"),
    path("patient/appointments/", patient_appointments_view, name="patient_appointments"),
    path("patient/appointments/book/", patient_book_appointment_view, name="patient_book_appointment"),
    path("patient/appointments/manage/", patient_appointments_manage_view, name="patient_appointments_manage"),
    path("receptionist/appointments/", receptionist_appointments_view, name="receptionist_appointments"),
    path("receptionist/appointments/manage/", receptionist_appointments_manage_view, name="receptionist_appointments_manage"),
    path("admin/appointments/", admin_appointments_view, name="admin_appointments"),
    # Phase 4 Step 4A Doctor Consultation Workspace
    path("doctor/consultation/<int:appointment_id>/", doctor_consultation_workspace_view, name="doctor_consultation_workspace"),
    # Phase 4 Step 4B Patient Medical History & Consultation Records
    path("patient/history/", patient_history_view, name="patient_history"),
    path("patient/consultation/<int:consultation_id>/", patient_consultation_detail_view, name="patient_consultation_detail"),
    path("patient/prescriptions/", patient_prescriptions_view, name="patient_prescriptions"),
    # Phase 4 Step 4C Digital Prescription PDF Downloads
    path("patient/prescriptions/<int:prescription_id>/download/", patient_prescription_download_view, name="patient_prescription_download"),
    path("doctor/prescriptions/<int:prescription_id>/download/", doctor_prescription_download_view, name="doctor_prescription_download"),
]
