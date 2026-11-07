"""
Core Admin Configuration
Hospital operations administration for departments, specialities, staff profiles,
doctor schedules, and appointments.
"""

from django.contrib import admin
from .models import (
    Department,
    Speciality,
    PatientProfile,
    DoctorProfile,
    DoctorSpeciality,
    ReceptionistProfile,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Appointment,
)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "head_of_department", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


@admin.register(Speciality)
class SpecialityAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "department", "is_active")
    list_filter = ("is_active", "department")
    search_fields = ("name", "code")


class DoctorSpecialityInline(admin.TabularInline):
    model = DoctorSpeciality
    extra = 1


@admin.register(DoctorProfile)
class DoctorProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "license_number", "department", "consultation_fee", "is_available_for_telehealth", "is_active")
    list_filter = ("is_active", "is_available_for_telehealth", "department")
    search_fields = ("user__username", "user__email", "license_number")
    inlines = [DoctorSpecialityInline]


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "gender", "blood_group", "emergency_contact_phone")
    search_fields = ("user__username", "user__email", "emergency_contact_phone")


@admin.register(ReceptionistProfile)
class ReceptionistProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "staff_id", "desk_location")
    search_fields = ("user__username", "staff_id")


@admin.register(DoctorSchedule)
class DoctorScheduleAdmin(admin.ModelAdmin):
    list_display = ("doctor", "weekday", "start_time", "end_time", "slot_duration_minutes", "is_active")
    list_filter = ("weekday", "is_active")
    search_fields = ("doctor__user__username", "doctor__license_number")


@admin.register(DoctorBreak)
class DoctorBreakAdmin(admin.ModelAdmin):
    list_display = ("doctor", "description", "weekday", "start_time", "end_time", "is_active")
    list_filter = ("weekday", "is_active")
    search_fields = ("doctor__user__username", "description")


@admin.register(DoctorHoliday)
class DoctorHolidayAdmin(admin.ModelAdmin):
    list_display = ("doctor", "holiday_date", "description")
    list_filter = ("holiday_date",)
    search_fields = ("doctor__user__username", "description")


@admin.register(DoctorUnavailablePeriod)
class DoctorUnavailablePeriodAdmin(admin.ModelAdmin):
    list_display = ("doctor", "start_datetime", "end_datetime", "reason")
    search_fields = ("doctor__user__username", "reason")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "doctor", "appointment_date", "start_time", "end_time", "appointment_type", "status")
    list_filter = ("status", "appointment_type", "appointment_date")
    search_fields = ("patient__user__username", "doctor__user__username", "reason_for_visit")
