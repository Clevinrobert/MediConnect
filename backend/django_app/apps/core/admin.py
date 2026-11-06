"""
Core Admin Configuration
Hospital operations administration for departments, specialities, and staff profiles.
"""

from django.contrib import admin
from .models import (
    Department,
    Speciality,
    PatientProfile,
    DoctorProfile,
    DoctorSpeciality,
    ReceptionistProfile,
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
