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
    AdminProfile,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Appointment,
    Consultation,
    ConsultationAmendment,
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
    ClinicalAuditLog,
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


@admin.register(AdminProfile)
class AdminProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "employee_id", "department_access", "office_location", "is_master_admin")
    list_filter = ("is_master_admin", "department_access")
    search_fields = ("user__username", "employee_id", "office_location")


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


class ConsultationAmendmentInline(admin.TabularInline):
    model = ConsultationAmendment
    extra = 0
    readonly_fields = ("created_at",)


@admin.register(Consultation)
class ConsultationAdmin(admin.ModelAdmin):
    list_display = ("id", "appointment", "patient", "doctor", "status", "started_at", "completed_at")
    list_filter = ("status", "started_at")
    search_fields = ("patient__user__username", "doctor__user__username", "diagnosis")
    inlines = [ConsultationAmendmentInline]


class PrescriptionItemInline(admin.TabularInline):
    model = PrescriptionItem
    extra = 0


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "prescription_number", "patient", "doctor", "status", "issued_at", "created_at")
    list_filter = ("status", "issued_at")
    search_fields = ("prescription_number", "patient__user__username", "doctor__user__username")
    inlines = [PrescriptionItemInline]


@admin.register(PrescriptionDocument)
class PrescriptionDocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "document_uuid", "prescription", "file_size_bytes", "generated_at")
    search_fields = ("document_uuid", "prescription__prescription_number")
    readonly_fields = ("prescription", "document_uuid", "file_path", "file_checksum_sha256", "file_size_bytes", "generated_at", "generated_by")


@admin.register(ClinicalAuditLog)
class ClinicalAuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "actor_username", "actor_role", "action", "resource_type", "resource_id", "outcome", "timestamp")
    list_filter = ("action", "resource_type", "outcome", "timestamp")
    search_fields = ("actor_username", "resource_id", "patient_id")
    readonly_fields = ("actor_id", "actor_username", "actor_role", "action", "resource_type", "resource_id", "patient_id", "ip_address", "timestamp", "outcome", "metadata")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

