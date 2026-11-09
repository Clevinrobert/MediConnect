"""
Core Django Forms
Clinical consultation documentation, amendments, and prescription drafting validation forms.
"""

from django import forms
from apps.core.models import WEEKDAY_CHOICES


class ConsultationDocumentationForm(forms.Form):
    """Form for documenting clinical findings during an active consultation."""

    chief_complaint = forms.CharField(
        label="Chief Complaint & Presenting Symptoms",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Describe primary symptoms, onset, and duration...",
            }
        ),
        help_text="Patient's primary presenting concern and clinical symptoms.",
    )

    examination_notes = forms.CharField(
        label="Physical & Clinical Examination Findings",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Record vital signs, physical exam observations, systemic review...",
            }
        ),
        help_text="Objective clinical findings, vitals (BP, HR, Temp), and physical exam details.",
    )

    diagnosis = forms.CharField(
        label="Clinical Diagnosis",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 2,
                "placeholder": "Provisional or definitive clinical diagnosis (ICD/condition)...",
            }
        ),
        help_text="Primary diagnosis and any secondary differentials.",
    )

    treatment_plan = forms.CharField(
        label="Treatment Plan & Clinical Advice",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Therapeutic plan, recommended investigations, lifestyle advice, follow-up instructions...",
            }
        ),
        help_text="Comprehensive management strategy, non-pharmacological advice, and follow-up timeline.",
    )


class ConsultationAmendmentForm(forms.Form):
    """Form for appending a non-destructive, auditable amendment to a completed consultation."""

    AMENDMENT_REASON_CHOICES = [
        ("Diagnostic Clarification", "Diagnostic Clarification"),
        ("Lab / Pathology Results Review", "Lab / Pathology Results Review"),
        ("Imaging / Radiology Report Follow-up", "Imaging / Radiology Report Follow-up"),
        ("Treatment Plan Refinement", "Treatment Plan Refinement"),
        ("Patient Follow-up Communication", "Patient Follow-up Communication"),
        ("Correction of Clerical Note", "Correction of Clerical Note"),
        ("Other", "Other (specify in notes)"),
    ]

    reason = forms.ChoiceField(
        label="Reason for Amendment",
        choices=AMENDMENT_REASON_CHOICES,
        widget=forms.Select(attrs={"class": "form-control"}),
        help_text="Select the clinical rationale for appending this addendum.",
    )

    amendment_note = forms.CharField(
        label="Amendment / Addendum Notes",
        required=True,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Enter detailed addendum notes. Original consultation documentation remains unchanged...",
            }
        ),
        help_text="Addendum content to be permanently attached to the completed clinical record.",
    )


class PrescriptionDraftForm(forms.Form):
    """Header-level clinical instructions and notes for an electronic prescription."""

    clinical_notes = forms.CharField(
        label="Prescription Clinical Instructions / Advice",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 2,
                "placeholder": "Special dietary precautions, allergy warnings, or general administration advice...",
            }
        ),
        help_text="General patient medication advice (optional).",
    )


# =============================================================================
# Phase 5B: Hospital Administration Forms (Departments & Specialities)
# =============================================================================

class DepartmentForm(forms.Form):
    """Administrative form for creating and updating clinical departments."""

    name = forms.CharField(
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Cardiology"}),
        label="Department Name",
    )
    code = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. CARDIO"}),
        label="Department Code",
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Scope of clinical practice..."}),
        label="Description",
    )
    head_of_department_id = forms.IntegerField(
        required=False,
        widget=forms.HiddenInput(),
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        label="Active Status",
    )

    def __init__(self, *args, department_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.department_id = department_id

    def clean_name(self):
        from apps.core.models import Department
        name = self.cleaned_data.get("name", "").strip()
        if not name:
            raise forms.ValidationError("Department name is required.")
        qs = Department.objects.filter(name__iexact=name)
        if self.department_id:
            qs = qs.exclude(id=self.department_id)
        if qs.exists():
            raise forms.ValidationError(f"A department named '{name}' already exists.")
        return name

    def clean_code(self):
        from apps.core.models import Department
        code = self.cleaned_data.get("code", "").strip().upper()
        if not code:
            raise forms.ValidationError("Department code is required.")
        qs = Department.objects.filter(code__iexact=code)
        if self.department_id:
            qs = qs.exclude(id=self.department_id)
        if qs.exists():
            raise forms.ValidationError(f"A department with code '{code}' already exists.")
        return code


class SpecialityForm(forms.Form):
    """Administrative form for creating and updating medical specialities."""

    name = forms.CharField(
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Interventional Cardiology"}),
        label="Speciality Name",
    )
    code = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. CARDIO_INT"}),
        label="Speciality Code",
    )
    department_id = forms.IntegerField(
        required=True,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Parent Department",
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Clinical focus and sub-speciality details..."}),
        label="Description",
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        label="Active Status",
    )

    def __init__(self, *args, speciality_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.speciality_id = speciality_id

    def clean_name(self):
        from apps.core.models import Speciality
        name = self.cleaned_data.get("name", "").strip()
        if not name:
            raise forms.ValidationError("Speciality name is required.")
        qs = Speciality.objects.filter(name__iexact=name)
        if self.speciality_id:
            qs = qs.exclude(id=self.speciality_id)
        if qs.exists():
            raise forms.ValidationError(f"A speciality named '{name}' already exists.")
        return name

    def clean_code(self):
        from apps.core.models import Speciality
        code = self.cleaned_data.get("code", "").strip().upper()
        if not code:
            raise forms.ValidationError("Speciality code is required.")
        qs = Speciality.objects.filter(code__iexact=code)
        if self.speciality_id:
            qs = qs.exclude(id=self.speciality_id)
        if qs.exists():
            raise forms.ValidationError(f"A speciality with code '{code}' already exists.")
        return code

    def clean_department_id(self):
        from apps.core.models import Department
        dept_id = self.cleaned_data.get("department_id")
        dept = Department.objects.filter(id=dept_id).first()
        if not dept:
            raise forms.ValidationError("Selected department does not exist.")
        if not dept.is_active:
            raise forms.ValidationError(f"Department '{dept.name}' is inactive. Specialities can only belong to active departments.")
        return dept_id


# =============================================================================
# Phase 5C: User & Doctor Account Management Forms
# =============================================================================

ROLE_CHOICES = [
    ("PATIENT", "Patient"),
    ("DOCTOR", "Doctor"),
    ("RECEPTIONIST", "Receptionist"),
    ("ADMIN", "Hospital Administrator"),
]


class AdminUserCreateForm(forms.Form):
    """Administrative form for provisioning new hospital system users."""

    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Unique login username"}),
        label="Username",
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "user@mediconnect.org"}),
        label="Email Address",
    )
    password = forms.CharField(
        min_length=8,
        required=True,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Min. 8 characters"}),
        label="Temporary Password",
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+1-555-0100"}),
        label="Phone Number",
    )
    roles = forms.MultipleChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        required=True,
        label="Assigned System Roles",
        help_text="Select one or more roles to grant appropriate system privileges.",
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        label="Active Account",
        help_text="Active users can authenticate and access authorized workflows.",
    )
    is_verified = forms.BooleanField(
        required=False,
        initial=True,
        label="Verified Identity",
        help_text="Designate account identity as verified.",
    )

    def clean_username(self):
        from apps.accounts.models import User
        username = self.cleaned_data.get("username", "").strip()
        if not username:
            raise forms.ValidationError("Username is required.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(f"A user with username '{username}' already exists.")
        return username

    def clean_email(self):
        from apps.accounts.models import User
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email address is required.")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(f"A user with email '{email}' already exists.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password", "")
        if len(password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters long.")
        return password

    def clean_roles(self):
        roles = self.cleaned_data.get("roles", [])
        if not roles:
            raise forms.ValidationError("At least one system role must be assigned.")
        return roles


class AdminUserEditForm(forms.Form):
    """Administrative form for updating existing user credentials and role assignments."""

    user_id = forms.IntegerField(
        required=True,
        widget=forms.HiddenInput(),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
        label="Email Address",
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Phone Number",
    )
    roles = forms.MultipleChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        required=True,
        label="Assigned System Roles",
    )
    is_active = forms.BooleanField(
        required=False,
        label="Active Account",
    )
    is_verified = forms.BooleanField(
        required=False,
        label="Verified Identity",
    )

    def clean_email(self):
        from apps.accounts.models import User
        email = self.cleaned_data.get("email", "").strip().lower()
        user_id = self.cleaned_data.get("user_id")
        if not email:
            raise forms.ValidationError("Email address is required.")
        qs = User.objects.filter(email__iexact=email)
        if user_id:
            qs = qs.exclude(id=user_id)
        if qs.exists():
            raise forms.ValidationError(f"Email '{email}' is already in use by another account.")
        return email

    def clean_roles(self):
        roles = self.cleaned_data.get("roles", [])
        if not roles:
            raise forms.ValidationError("At least one system role must be assigned.")
        return roles


class AdminDoctorCreateForm(forms.Form):
    """Administrative form for provisioning doctor accounts, profiles, and speciality mappings."""

    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. dr_watson"}),
        label="Username",
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "watson@mediconnect.org"}),
        label="Email Address",
    )
    password = forms.CharField(
        min_length=8,
        required=True,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Min. 8 characters"}),
        label="Temporary Password",
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+1-555-0199"}),
        label="Phone Number",
    )
    license_number = forms.CharField(
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. MD-123456"}),
        label="Medical License Number",
    )
    department_id = forms.IntegerField(
        required=True,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Clinical Department",
    )
    speciality_ids = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        label="Clinical Specialities",
        help_text="Select specialities within the doctor's clinical practice.",
    )
    primary_speciality_id = forms.IntegerField(
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Primary Speciality",
    )
    consultation_fee = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        initial=0.00,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
        label="Consultation Fee ($)",
    )
    qualifications = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. MBBS, MD, FACC"}),
        label="Medical Qualifications",
    )
    years_of_experience = forms.IntegerField(
        min_value=0,
        initial=0,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        label="Years of Clinical Experience",
    )
    bio = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Brief clinical bio and clinical background..."}),
        label="Clinical Biography",
    )
    is_available_for_telehealth = forms.BooleanField(
        required=False,
        initial=True,
        label="Available for Telehealth",
        help_text="Doctor can accept remote telehealth video appointments.",
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        label="Active Status",
        help_text="Active doctors are eligible for scheduling, slot generation, and booking.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import Department, Speciality
        dept_choices = [("", "-- Select Department --")] + [
            (d.id, f"{d.name} ({d.code})") for d in Department.objects.filter(is_active=True).order_by("name")
        ]
        self.fields["department_id"].widget.choices = dept_choices
        spec_choices = [
            (s.id, f"{s.name} ({s.department.code})")
            for s in Speciality.objects.filter(is_active=True).select_related("department").order_by("department__name", "name")
        ]
        self.fields["speciality_ids"].choices = spec_choices
        primary_choices = [("", "-- Select Primary Speciality (Optional) --")] + [
            (s.id, f"{s.name} ({s.department.code})")
            for s in Speciality.objects.filter(is_active=True).select_related("department").order_by("department__name", "name")
        ]
        self.fields["primary_speciality_id"].widget.choices = primary_choices

    def clean_username(self):
        from apps.accounts.models import User
        username = self.cleaned_data.get("username", "").strip()
        if not username:
            raise forms.ValidationError("Username is required.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(f"A user with username '{username}' already exists.")
        return username

    def clean_email(self):
        from apps.accounts.models import User
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email address is required.")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(f"A user with email '{email}' already exists.")
        return email

    def clean_license_number(self):
        from apps.core.models import DoctorProfile
        license_num = self.cleaned_data.get("license_number", "").strip().upper()
        if not license_num:
            raise forms.ValidationError("Medical license number is required.")
        if DoctorProfile.objects.filter(license_number__iexact=license_num).exists():
            raise forms.ValidationError(f"License number '{license_num}' is already registered to another doctor.")
        return license_num

    def clean_department_id(self):
        from apps.core.models import Department
        dept_id = self.cleaned_data.get("department_id")
        if not dept_id:
            raise forms.ValidationError("A clinical department must be selected.")
        dept = Department.objects.filter(id=dept_id).first()
        if not dept:
            raise forms.ValidationError("Selected department does not exist.")
        if not dept.is_active:
            raise forms.ValidationError(f"Department '{dept.name}' is inactive. Cannot assign doctors to inactive departments.")
        return dept_id

    def clean(self):
        cleaned_data = super().clean()
        speciality_ids = [int(s) for s in cleaned_data.get("speciality_ids") or []]
        primary_id = cleaned_data.get("primary_speciality_id")
        if primary_id:
            try:
                primary_id = int(primary_id)
            except (ValueError, TypeError):
                primary_id = None
        if primary_id and speciality_ids and primary_id not in speciality_ids:
            self.add_error("primary_speciality_id", "Primary speciality must be one of the doctor's selected specialities.")
        return cleaned_data


class AdminDoctorEditForm(forms.Form):
    """Administrative form for updating existing doctor credentials, department, and specialities."""

    doctor_id = forms.IntegerField(
        required=True,
        widget=forms.HiddenInput(),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
        label="Email Address",
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Phone Number",
    )
    license_number = forms.CharField(
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Medical License Number",
    )
    department_id = forms.IntegerField(
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Clinical Department",
    )
    speciality_ids = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        label="Clinical Specialities",
    )
    primary_speciality_id = forms.IntegerField(
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Primary Speciality",
    )
    consultation_fee = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
        label="Consultation Fee ($)",
    )
    qualifications = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Medical Qualifications",
    )
    years_of_experience = forms.IntegerField(
        min_value=0,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        label="Years of Experience",
    )
    bio = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        label="Clinical Biography",
    )
    is_available_for_telehealth = forms.BooleanField(
        required=False,
        label="Available for Telehealth",
    )
    is_active = forms.BooleanField(
        required=False,
        label="Active Status",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import Department, Speciality
        dept_choices = [("", "-- Unassigned --")] + [
            (d.id, f"{d.name} ({d.code})") for d in Department.objects.all().order_by("name")
        ]
        self.fields["department_id"].widget.choices = dept_choices
        spec_choices = [
            (s.id, f"{s.name} ({s.department.code})")
            for s in Speciality.objects.all().select_related("department").order_by("department__name", "name")
        ]
        self.fields["speciality_ids"].choices = spec_choices
        primary_choices = [("", "-- Select Primary Speciality (Optional) --")] + [
            (s.id, f"{s.name} ({s.department.code})")
            for s in Speciality.objects.all().select_related("department").order_by("department__name", "name")
        ]
        self.fields["primary_speciality_id"].widget.choices = primary_choices

    def clean_license_number(self):
        from apps.core.models import DoctorProfile
        license_num = self.cleaned_data.get("license_number", "").strip().upper()
        doctor_id = self.cleaned_data.get("doctor_id")
        if not license_num:
            raise forms.ValidationError("Medical license number is required.")
        qs = DoctorProfile.objects.filter(license_number__iexact=license_num)
        if doctor_id:
            qs = qs.exclude(id=doctor_id)
        if qs.exists():
            raise forms.ValidationError(f"License number '{license_num}' is already registered to another doctor.")
        return license_num

    def clean_email(self):
        from apps.accounts.models import User
        from apps.core.models import DoctorProfile
        email = self.cleaned_data.get("email", "").strip().lower()
        doctor_id = self.cleaned_data.get("doctor_id")
        if not email:
            raise forms.ValidationError("Email address is required.")
        qs = User.objects.filter(email__iexact=email)
        if doctor_id:
            doc = DoctorProfile.objects.filter(id=doctor_id).first()
            if doc:
                qs = qs.exclude(id=doc.user_id)
        if qs.exists():
            raise forms.ValidationError(f"Email '{email}' is already in use by another account.")
        return email

    def clean_department_id(self):
        from apps.core.models import Department, DoctorProfile
        dept_id = self.cleaned_data.get("department_id")
        if not dept_id:
            return None
        dept = Department.objects.filter(id=dept_id).first()
        if not dept:
            raise forms.ValidationError("Selected department does not exist.")
        doctor_id = self.cleaned_data.get("doctor_id")
        doc = DoctorProfile.objects.filter(id=doctor_id).first() if doctor_id else None
        # Allow keeping existing department even if inactive, but forbid switching to an inactive one
        if not dept.is_active and (not doc or doc.department_id != dept.id):
            raise forms.ValidationError(f"Department '{dept.name}' is inactive. Cannot reassign doctors to inactive departments.")
        return dept_id

    def clean(self):
        cleaned_data = super().clean()
        speciality_ids = [int(s) for s in cleaned_data.get("speciality_ids") or []]
        primary_id = cleaned_data.get("primary_speciality_id")
        if primary_id:
            try:
                primary_id = int(primary_id)
            except (ValueError, TypeError):
                primary_id = None
        if primary_id and speciality_ids and primary_id not in speciality_ids:
            self.add_error("primary_speciality_id", "Primary speciality must be one of the doctor's selected specialities.")
        return cleaned_data


# =============================================================================
# Phase 5D: Schedule, Break, Holiday & Unavailable Period Forms
# =============================================================================

class AdminScheduleForm(forms.Form):
    doctor_id = forms.ChoiceField(
        choices=[],
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Doctor"
    )
    weekday = forms.ChoiceField(
        choices=WEEKDAY_CHOICES,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Day of Week"
    )
    start_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
        label="Start Time"
    )
    end_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
        label="End Time"
    )
    slot_duration_minutes = forms.IntegerField(
        initial=30,
        min_value=5,
        max_value=240,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        label="Slot Duration (Minutes)"
    )
    effective_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
        label="Effective From"
    )
    effective_until = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
        label="Effective Until"
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        label="Active"
    )
    schedule_id = forms.IntegerField(required=False, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import DoctorProfile
        doctors = DoctorProfile.objects.select_related("user", "department").filter(is_active=True).order_by("user__username")
        self.fields["doctor_id"].choices = [
            (d.id, f"Dr. {d.user.username} - {d.department.name if d.department else 'General'}")
            for d in doctors
        ]

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get("start_time")
        end = cleaned_data.get("end_time")
        from_d = cleaned_data.get("effective_from")
        until_d = cleaned_data.get("effective_until")

        if start and end and start >= end:
            self.add_error("start_time", "Start time must precede end time.")
        if from_d and until_d and from_d > until_d:
            self.add_error("effective_from", "Effective from date cannot be after effective until date.")
        return cleaned_data


class AdminBreakForm(forms.Form):
    doctor_id = forms.ChoiceField(
        choices=[],
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Doctor"
    )
    weekday = forms.ChoiceField(
        choices=[("", "Daily (All Active Days)")] + list(WEEKDAY_CHOICES),
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Day of Week"
    )
    start_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
        label="Break Start Time"
    )
    end_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}),
        label="Break End Time"
    )
    description = forms.CharField(
        max_length=100,
        initial="Lunch Break",
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Description"
    )
    effective_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
        label="Effective From"
    )
    effective_until = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
        label="Effective Until"
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        label="Active"
    )
    break_id = forms.IntegerField(required=False, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import DoctorProfile
        doctors = DoctorProfile.objects.select_related("user", "department").filter(is_active=True).order_by("user__username")
        self.fields["doctor_id"].choices = [
            (d.id, f"Dr. {d.user.username} - {d.department.name if d.department else 'General'}")
            for d in doctors
        ]

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get("start_time")
        end = cleaned_data.get("end_time")
        from_d = cleaned_data.get("effective_from")
        until_d = cleaned_data.get("effective_until")

        if start and end and start >= end:
            self.add_error("start_time", "Break start time must precede end time.")
        if from_d and until_d and from_d > until_d:
            self.add_error("effective_from", "Effective from date cannot be after effective until date.")
        return cleaned_data


class AdminHolidayForm(forms.Form):
    doctor_id = forms.ChoiceField(
        choices=[],
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Target Doctor"
    )
    holiday_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
        label="Holiday Date"
    )
    description = forms.CharField(
        max_length=255,
        initial="Hospital Closure / Public Holiday",
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Description / Reason"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import DoctorProfile
        doctors = DoctorProfile.objects.select_related("user", "department").filter(is_active=True).order_by("user__username")
        doc_choices = [("", "-- Hospital-Wide (All Doctors) --")] + [
            (d.id, f"Dr. {d.user.username} - {d.department.name if d.department else 'General'}")
            for d in doctors
        ]
        self.fields["doctor_id"].choices = doc_choices


class AdminUnavailablePeriodForm(forms.Form):
    doctor_id = forms.ChoiceField(
        choices=[],
        widget=forms.Select(attrs={"class": "form-control"}),
        label="Doctor"
    )
    start_datetime = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
        label="Start Date & Time"
    )
    end_datetime = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
        label="End Date & Time"
    )
    reason = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Reason (e.g. Emergency Surgery, Conference)"
    )
    period_id = forms.IntegerField(required=False, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import DoctorProfile
        doctors = DoctorProfile.objects.select_related("user", "department").filter(is_active=True).order_by("user__username")
        self.fields["doctor_id"].choices = [
            (d.id, f"Dr. {d.user.username} - {d.department.name if d.department else 'General'}")
            for d in doctors
        ]

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get("start_datetime")
        end = cleaned_data.get("end_datetime")

        if start and end and start >= end:
            self.add_error("start_datetime", "Start datetime must precede end datetime.")
        return cleaned_data

