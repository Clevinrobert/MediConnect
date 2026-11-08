"""
Core Django Forms
Clinical consultation documentation, amendments, and prescription drafting validation forms.
"""

from django import forms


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


