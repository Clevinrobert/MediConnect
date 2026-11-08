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

