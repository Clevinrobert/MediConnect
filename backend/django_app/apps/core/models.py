"""
Core Models
Hospital domain models for departments, specialities, user role profiles,
doctor schedules, breaks, holidays, unavailable periods, and appointments.
Authoritative schema definitions managed via Django ORM migrations.
"""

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
