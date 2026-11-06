"""
Core Models
Hospital domain models for departments, specialities, and user role profiles.
Authoritative schema definitions managed via Django ORM migrations.
"""

from django.db import models
from django.conf import settings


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
