"""
Core Models
Hospital domain models for departments, specialities, user role profiles,
doctor schedules, breaks, holidays, unavailable periods, and appointments.
Authoritative schema definitions managed via Django ORM migrations.
"""

import uuid
from django.db import models
from django.conf import settings


WEEKDAY_CHOICES = [
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
]


class Department(models.Model):
    """Hospital clinical department (e.g., Cardiology, Neurology, Pediatrics)."""
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True, db_index=True)
    code = models.CharField(max_length=20, unique=True, db_index=True)
    description = models.TextField(blank=True, default="")
    head_of_department = models.ForeignKey(
        "core.DoctorProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_departments"
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "departments"
        verbose_name = "Department"
        verbose_name_plural = "Departments"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Speciality(models.Model):
    """Medical speciality belonging to a department."""
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True, db_index=True)
    code = models.CharField(max_length=30, unique=True, db_index=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name="specialities"
    )
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "specialities"
        verbose_name = "Speciality"
        verbose_name_plural = "Specialities"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.department.code})"


class PatientProfile(models.Model):
    """
    Patient demographics and baseline medical info.
    One-to-one relationship with the authenticated user.
    """
    GENDER_CHOICES = [
        ("MALE", "Male"),
        ("FEMALE", "Female"),
        ("OTHER", "Other"),
    ]

    BLOOD_GROUP_CHOICES = [
        ("A+", "A+"),
        ("A-", "A-"),
        ("B+", "B+"),
        ("B-", "B-"),
        ("AB+", "AB+"),
        ("AB-", "AB-"),
        ("O+", "O+"),
        ("O-", "O-"),
        ("UNKNOWN", "Unknown"),
    ]

    id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="patient_profile"
    )
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True, default="")
    blood_group = models.CharField(max_length=10, choices=BLOOD_GROUP_CHOICES, blank=True, default="UNKNOWN")
    emergency_contact_name = models.CharField(max_length=100, blank=True, default="")
    emergency_contact_phone = models.CharField(max_length=20, blank=True, default="")
    address = models.TextField(blank=True, default="")
    medical_history_summary = models.TextField(
        blank=True,
        default="",
        help_text="Confidential baseline allergies and chronic condition summary."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "patient_profiles"
        verbose_name = "Patient Profile"
        verbose_name_plural = "Patient Profiles"

    def __str__(self):
        return f"Patient: {self.user.username} ({self.user.email})"


class DoctorProfile(models.Model):
    """
    Doctor credentials, department affiliation, consultation fees and clinical bio.
    One-to-one relationship with the authenticated user.
    """
    id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="doctor_profile"
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctors"
    )
    license_number = models.CharField(max_length=100, unique=True, db_index=True)
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    bio = models.TextField(blank=True, default="")
    qualifications = models.CharField(max_length=255, blank=True, default="")
    years_of_experience = models.PositiveIntegerField(default=0)
    is_available_for_telehealth = models.BooleanField(default=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    specialities = models.ManyToManyField(
        Speciality,
        through="DoctorSpeciality",
        related_name="doctors",
        blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "doctor_profiles"
        verbose_name = "Doctor Profile"
        verbose_name_plural = "Doctor Profiles"
        ordering = ["user__username"]

    def __str__(self):
        dept_code = self.department.code if self.department else "Unassigned"
        return f"Dr. {self.user.username} - {dept_code} ({self.license_number})"


class DoctorSpeciality(models.Model):
    """Intermediate mapping table between doctors and multiple clinical specialities."""
    id = models.BigAutoField(primary_key=True)
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name="doctor_speciality_mappings"
    )
    speciality = models.ForeignKey(
        Speciality,
        on_delete=models.CASCADE,
        related_name="speciality_doctor_mappings"
    )
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "doctor_specialities"
        unique_together = ("doctor", "speciality")
        verbose_name = "Doctor Speciality"
        verbose_name_plural = "Doctor Specialities"

    def __str__(self):
        return f"{self.doctor.user.username} -> {self.speciality.name}"


class ReceptionistProfile(models.Model):
    """
    Front-desk staff profile for hospital receptionists.
    One-to-one relationship with the authenticated user.
    """
    id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="receptionist_profile"
    )
    staff_id = models.CharField(max_length=50, unique=True, db_index=True)
    desk_location = models.CharField(max_length=100, blank=True, default="")
    shift_details = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "receptionist_profiles"
        verbose_name = "Receptionist Profile"
        verbose_name_plural = "Receptionist Profiles"

    def __str__(self):
        return f"Receptionist: {self.user.username} (Staff ID: {self.staff_id})"


class AdminProfile(models.Model):
    """
    Hospital administrator profile for executive governance, departmental auditing,
    and institutional credential management.
    """
    id = models.BigAutoField(primary_key=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_profile"
    )
    employee_id = models.CharField(max_length=50, unique=True, db_index=True)
    department_access = models.CharField(max_length=100, default="GLOBAL")
    office_location = models.CharField(max_length=150, blank=True, default="Executive Suite 100")
    is_master_admin = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "admin_profiles"
        verbose_name = "Admin Profile"
        verbose_name_plural = "Admin Profiles"

    def __str__(self):
        return f"Administrator: {self.user.username} (Employee ID: {self.employee_id})"


# =============================================================================
# Phase 3: Doctor Availability & Appointment Scheduling Models
# =============================================================================

class DoctorSchedule(models.Model):
    """
    Regular weekly working hours and slot durations for a doctor.
    Supports multiple shifts/periods per weekday (e.g., Morning 09:00-12:00, Afternoon 14:00-17:00).
    """
    id = models.BigAutoField(primary_key=True)
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name="schedules"
    )
    weekday = models.PositiveSmallIntegerField(
        choices=WEEKDAY_CHOICES,
        db_index=True,
        help_text="0=Monday, 1=Tuesday, ..., 6=Sunday"
    )
    start_time = models.TimeField(db_index=True)
    end_time = models.TimeField(db_index=True)
    slot_duration_minutes = models.PositiveIntegerField(
        default=30,
        help_text="Duration per appointment slot in minutes (e.g. 15, 30, 45, 60)"
    )
    effective_from = models.DateField(null=True, blank=True)
    effective_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "doctor_schedules"
        verbose_name = "Doctor Working Schedule"
        verbose_name_plural = "Doctor Working Schedules"
        ordering = ["weekday", "start_time"]
        indexes = [
            models.Index(fields=["doctor", "weekday", "is_active"]),
        ]

    def __str__(self):
        day_name = dict(WEEKDAY_CHOICES).get(self.weekday, str(self.weekday))
        return f"Dr. {self.doctor.user.username} - {day_name} ({self.start_time.strftime('%H:%M')} - {self.end_time.strftime('%H:%M')})"


class DoctorBreak(models.Model):
    """
    Recurring or scheduled breaks during a doctor's working hours (e.g. Lunch 12:30-13:30).
    Slots falling inside this period are excluded from public booking.
    """
    id = models.BigAutoField(primary_key=True)
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name="breaks"
    )
    weekday = models.PositiveSmallIntegerField(
        choices=WEEKDAY_CHOICES,
        null=True,
        blank=True,
        db_index=True,
        help_text="Null applies to all active days, or specific weekday 0-6"
    )
    start_time = models.TimeField()
    end_time = models.TimeField()
    description = models.CharField(max_length=100, default="Lunch Break")
    effective_from = models.DateField(null=True, blank=True)
    effective_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "doctor_breaks"
        verbose_name = "Doctor Break"
        verbose_name_plural = "Doctor Breaks"
        ordering = ["weekday", "start_time"]
        indexes = [
            models.Index(fields=["doctor", "is_active"]),
        ]

    def __str__(self):
        day_str = dict(WEEKDAY_CHOICES).get(self.weekday, "Daily") if self.weekday is not None else "Daily"
        return f"Dr. {self.doctor.user.username} - {self.description} ({day_str} {self.start_time.strftime('%H:%M')}-{self.end_time.strftime('%H:%M')})"


class DoctorHoliday(models.Model):
    """
    Full-day or specific calendar day off for a doctor or hospital closure.
    No appointment slots are offered on this date.
    """
    id = models.BigAutoField(primary_key=True)
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name="holidays"
    )
    holiday_date = models.DateField(db_index=True)
    description = models.CharField(max_length=255, blank=True, default="Annual Leave / Public Holiday")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "doctor_holidays"
        unique_together = ("doctor", "holiday_date")
        verbose_name = "Doctor Holiday"
        verbose_name_plural = "Doctor Holidays"
        ordering = ["holiday_date"]

    def __str__(self):
        return f"Dr. {self.doctor.user.username} - Holiday on {self.holiday_date} ({self.description})"


class DoctorUnavailablePeriod(models.Model):
    """
    Specific date-time range when a doctor is unavailable (e.g. emergency surgery, conference).
    Blocks overlapping slots across the specified interval.
    """
    id = models.BigAutoField(primary_key=True)
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name="unavailable_periods"
    )
    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField(db_index=True)
    reason = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "doctor_unavailable_periods"
        verbose_name = "Doctor Unavailable Period"
        verbose_name_plural = "Doctor Unavailable Periods"
        ordering = ["start_datetime"]
        indexes = [
            models.Index(fields=["doctor", "start_datetime", "end_datetime"]),
        ]

    def __str__(self):
        return f"Dr. {self.doctor.user.username} - Unavailable {self.start_datetime.strftime('%Y-%m-%d %H:%M')} to {self.end_datetime.strftime('%Y-%m-%d %H:%M')}"


class Appointment(models.Model):
    """
    Clinical appointment between a verified Patient and Doctor.
    Guaranteed no double-booking via atomic database transactions and locking.
    """
    TYPE_CHOICES = [
        ("IN_PERSON", "In-Person Consultation"),
        ("TELEHEALTH", "Telehealth Video Consultation"),
    ]

    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("CONFIRMED", "Confirmed"),
        ("IN_PROGRESS", "In Progress"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
        ("NO_SHOW", "No Show"),
    ]

    id = models.BigAutoField(primary_key=True)
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.PROTECT,
        related_name="appointments"
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="appointments"
    )
    appointment_date = models.DateField(db_index=True)
    start_time = models.TimeField(db_index=True)
    end_time = models.TimeField(db_index=True)
    appointment_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
        default="IN_PERSON",
        db_index=True
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="CONFIRMED",
        db_index=True
    )
    reason_for_visit = models.TextField(blank=True, default="")
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_appointments"
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_appointments"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "appointments"
        verbose_name = "Appointment"
        verbose_name_plural = "Appointments"
        ordering = ["appointment_date", "start_time"]
        indexes = [
            models.Index(fields=["doctor", "appointment_date", "status"]),
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["appointment_date", "status"]),
        ]

    def __str__(self):
        return f"Apt #{self.id}: {self.patient.user.username} with Dr. {self.doctor.user.username} on {self.appointment_date} ({self.start_time.strftime('%H:%M')}-{self.end_time.strftime('%H:%M')}) [{self.status}]"


# =============================================================================
# Phase 4: Clinical Consultations, Medical Records & Digital Prescriptions
# =============================================================================

class Consultation(models.Model):
    """
    Clinical consultation record for an appointment.
    Represents the encounter between an assigned Doctor and Patient.
    One-to-one relationship with Appointment.
    """
    STATUS_CHOICES = [
        ("IN_PROGRESS", "In Progress"),
        ("COMPLETED", "Completed"),
    ]

    id = models.BigAutoField(primary_key=True)
    appointment = models.OneToOneField(
        Appointment,
        on_delete=models.PROTECT,
        related_name="consultation"
    )
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.PROTECT,
        related_name="consultations"
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="consultations"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="IN_PROGRESS",
        db_index=True
    )
    chief_complaint = models.TextField(blank=True, default="")
    examination_notes = models.TextField(blank=True, default="")
    diagnosis = models.TextField(blank=True, default="")
    treatment_plan = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "consultations"
        verbose_name = "Clinical Consultation"
        verbose_name_plural = "Clinical Consultations"
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["doctor", "status"]),
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["status", "completed_at"]),
        ]

    def __str__(self):
        return f"Consultation #{self.id} for Apt #{self.appointment_id} - Dr. {self.doctor.user.username} with {self.patient.user.username} [{self.status}]"


class ConsultationAmendment(models.Model):
    """
    Auditable addendum/revision to a completed consultation.
    Preserves original consultation notes from being silently overwritten.
    """
    id = models.BigAutoField(primary_key=True)
    consultation = models.ForeignKey(
        Consultation,
        on_delete=models.PROTECT,
        related_name="amendments"
    )
    amended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="consultation_amendments"
    )
    amendment_note = models.TextField()
    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "consultation_amendments"
        verbose_name = "Consultation Amendment"
        verbose_name_plural = "Consultation Amendments"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["consultation", "created_at"]),
        ]

    def __str__(self):
        return f"Amendment #{self.id} on Consultation #{self.consultation_id} by {self.amended_by.username}"


class Prescription(models.Model):
    """
    Electronic medical prescription issued by a Doctor during a Consultation.
    Lifecycle: DRAFT -> ISSUED -> CANCELLED.
    Issued prescriptions are immutable and cannot be silently modified.
    """
    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("ISSUED", "Issued"),
        ("CANCELLED", "Cancelled"),
    ]

    id = models.BigAutoField(primary_key=True)
    consultation = models.ForeignKey(
        Consultation,
        on_delete=models.PROTECT,
        related_name="prescriptions"
    )
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.PROTECT,
        related_name="prescriptions"
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="prescriptions"
    )
    prescription_number = models.CharField(
        max_length=64,
        unique=True,
        db_index=True
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="DRAFT",
        db_index=True
    )
    clinical_notes = models.TextField(blank=True, default="")
    issued_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_prescriptions"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "prescriptions"
        verbose_name = "Prescription"
        verbose_name_plural = "Prescriptions"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["doctor", "status"]),
            models.Index(fields=["consultation", "status"]),
        ]

    def __str__(self):
        return f"Prescription {self.prescription_number} ({self.status}) for {self.patient.user.username}"


class PrescriptionItem(models.Model):
    """
    Individual medication item prescribed as part of an electronic prescription.
    """
    id = models.BigAutoField(primary_key=True)
    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.PROTECT,
        related_name="items"
    )
    medication_name = models.CharField(max_length=200, db_index=True)
    strength = models.CharField(max_length=100, blank=True, default="")
    dosage = models.CharField(max_length=100)
    route = models.CharField(max_length=50, default="Oral")
    frequency = models.CharField(max_length=100)
    duration = models.CharField(max_length=100)
    quantity = models.CharField(max_length=50)
    instructions = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "prescription_items"
        verbose_name = "Prescription Item"
        verbose_name_plural = "Prescription Items"
        ordering = ["id"]

    def __str__(self):
        return f"{self.medication_name} ({self.dosage}, {self.frequency}) - Rx #{self.prescription.prescription_number}"


class PrescriptionDocument(models.Model):
    """
    Generated PDF document metadata and protected filesystem storage tracking.
    """
    id = models.BigAutoField(primary_key=True)
    prescription = models.OneToOneField(
        Prescription,
        on_delete=models.PROTECT,
        related_name="document"
    )
    document_uuid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        db_index=True
    )
    file_path = models.CharField(max_length=500)
    file_checksum_sha256 = models.CharField(max_length=64)
    file_size_bytes = models.BigIntegerField(default=0)
    generated_at = models.DateTimeField(auto_now_add=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    class Meta:
        db_table = "prescription_documents"
        verbose_name = "Prescription Document"
        verbose_name_plural = "Prescription Documents"
        ordering = ["-generated_at"]

    def __str__(self):
        return f"Document {self.document_uuid} for Rx #{self.prescription.prescription_number}"


class ClinicalAuditLog(models.Model):
    """
    Append-only clinical audit log recording all reads, writes, and document access.
    Modifications and deletions are blocked at the application/model level.
    """
    id = models.BigAutoField(primary_key=True)
    actor_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    actor_username = models.CharField(max_length=150, blank=True, default="")
    actor_role = models.CharField(max_length=50, blank=True, default="")
    action = models.CharField(max_length=64, db_index=True)
    resource_type = models.CharField(max_length=64, db_index=True)
    resource_id = models.CharField(max_length=128)
    patient_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    outcome = models.CharField(max_length=20, default="SUCCESS", db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "clinical_audit_logs"
        verbose_name = "Clinical Audit Log"
        verbose_name_plural = "Clinical Audit Logs"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["resource_type", "resource_id"]),
            models.Index(fields=["actor_id", "action"]),
            models.Index(fields=["patient_id", "timestamp"]),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionError("ClinicalAuditLog records are append-only and cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("ClinicalAuditLog records cannot be deleted.")

    def __str__(self):
        return f"Audit #{self.id}: {self.actor_username} [{self.action}] on {self.resource_type}:{self.resource_id} ({self.outcome})"


class Notification(models.Model):
    """
    In-app user notification for clinical, scheduling, and operational alerts.
    """
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications"
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    event_type = models.CharField(max_length=50, db_index=True)
    resource_type = models.CharField(max_length=50, blank=True, default="")
    resource_id = models.CharField(max_length=50, blank=True, default="")
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    deduplication_key = models.CharField(
        max_length=128,
        null=True,
        blank=True,
        db_index=True,
        help_text="Deterministic idempotency key. NULL for non-deduplicated system announcements."
    )

    class Meta:
        db_table = "notifications"
        verbose_name = "Notification"
        verbose_name_plural = "Notifications"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "deduplication_key"],
                name="unique_user_deduplication_key"
            )
        ]
        indexes = [
            models.Index(fields=["user", "is_read"]),
            models.Index(fields=["user", "-created_at"]),
        ]

    def __str__(self):
        return f"Notification #{self.id} for {self.user.username}: {self.title}"
