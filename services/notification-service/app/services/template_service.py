"""
Anti-Injection Safe Notification Template Service.
Renders message templates with HTML escaping and strict placeholder sanitization.
Enforces the Clinical Privacy Invariant: NO clinical diagnoses, medications, or dosages.
"""

import re
import html
import logging
from typing import Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from app.repositories.template_repository import TemplateRepository
from app.models.template import NotificationTemplate

logger = logging.getLogger(__name__)

# Standard canonical templates
DEFAULT_TEMPLATES = {
    ("APPOINTMENT_BOOKED", "in_app"): {
        "name": "appointment_booked_in_app",
        "subject": "Appointment Confirmed",
        "body": "Your appointment scheduled for {appointment_date} at {appointment_time} has been confirmed.",
    },
    ("APPOINTMENT_BOOKED", "email"): {
        "name": "appointment_booked_email",
        "subject": "MediConnect: Appointment Confirmed for {appointment_date}",
        "body": "Dear {patient_name},\n\nYour appointment scheduled for {appointment_date} at {appointment_time} has been confirmed.\n\nThank you for choosing MediConnect.",
    },
    ("APPOINTMENT_BOOKED", "sms"): {
        "name": "appointment_booked_sms",
        "subject": "Appointment Confirmed",
        "body": "MediConnect: Your appointment is confirmed for {appointment_date} at {appointment_time}.",
    },
    ("APPOINTMENT_CANCELLED", "in_app"): {
        "name": "appointment_cancelled_in_app",
        "subject": "Appointment Cancelled",
        "body": "Your appointment scheduled for {appointment_date} has been cancelled.",
    },
    ("APPOINTMENT_CANCELLED", "email"): {
        "name": "appointment_cancelled_email",
        "subject": "MediConnect: Appointment Cancelled",
        "body": "Dear {patient_name},\n\nYour appointment scheduled for {appointment_date} has been cancelled. Please visit the portal if you need to reschedule.",
    },
    ("APPOINTMENT_RESCHEDULED", "in_app"): {
        "name": "appointment_rescheduled_in_app",
        "subject": "Appointment Rescheduled",
        "body": "Your appointment has been rescheduled to {appointment_date} at {appointment_time}.",
    },
    ("APPOINTMENT_REMINDER", "in_app"): {
        "name": "appointment_reminder_in_app",
        "subject": "Upcoming Appointment Reminder",
        "body": "Reminder: You have an upcoming appointment scheduled on {appointment_date} at {appointment_time}.",
    },
    ("APPOINTMENT_REMINDER", "sms"): {
        "name": "appointment_reminder_sms",
        "subject": "Appointment Reminder",
        "body": "MediConnect Reminder: You have an appointment tomorrow at {appointment_time}.",
    },
    # Clinical Privacy Invariant: NO diagnosis, NO medication names or dosages
    ("PRESCRIPTION_ISSUED", "in_app"): {
        "name": "prescription_issued_in_app",
        "subject": "Prescription Available",
        "body": "Prescription #{prescription_id} is available for download in your patient portal.",
    },
    ("PRESCRIPTION_ISSUED", "email"): {
        "name": "prescription_issued_email",
        "subject": "MediConnect: New Prescription Available",
        "body": "Dear {patient_name},\n\nA new prescription #{prescription_id} has been issued and is available for secure download in your patient portal.\n\nPlease log in to MediConnect to view and download your prescription.",
    },
    ("CONSULTATION_COMPLETED", "in_app"): {
        "name": "consultation_completed_in_app",
        "subject": "Consultation Summary Available",
        "body": "Your consultation has concluded. Your after-care summary is now available in the portal.",
    },
}

# Forbidden clinical keys to guard against PHI/PII leakage in notification text
FORBIDDEN_CLINICAL_KEYS = {
    "diagnosis",
    "clinical_notes",
    "medication_name",
    "dosage",
    "instructions",
    "findings",
    "private_notes",
}


class TemplateService:
    """Safe template rendering service."""

    @staticmethod
    def sanitize_context(context: Dict[str, Any]) -> Dict[str, str]:
        """
        Sanitize context variables:
        - Drops forbidden clinical fields to enforce clinical privacy.
        - HTML-escapes all string values to prevent injection / XSS.
        """
        sanitized = {}
        for key, val in context.items():
            k_lower = key.lower()
            if k_lower in FORBIDDEN_CLINICAL_KEYS:
                logger.warning(
                    f"Blocked forbidden clinical key '{key}' from notification context to preserve privacy"
                )
                continue
            if val is None:
                sanitized[key] = ""
            elif isinstance(val, (int, float, bool)):
                sanitized[key] = str(val)
            else:
                sanitized[key] = html.escape(str(val))
        return sanitized

    @classmethod
    def render_string(cls, template_str: str, context: Dict[str, Any]) -> str:
        """
        Render a string template safely by substituting {variable} tokens.
        Tokens not found in context are left empty or preserved safely.
        """
        if not template_str:
            return ""

        sanitized = cls.sanitize_context(context)

        def repl(match: re.Match) -> str:
            var_name = match.group(1)
            return str(sanitized.get(var_name, f"{{{var_name}}}"))

        # Match single braces {var_name}
        return re.sub(r"\{([a-zA-Z0-9_]+)\}", repl, template_str)

    @classmethod
    def render(
        cls,
        db: Session,
        event_type: str,
        channel: str,
        context: Dict[str, Any],
    ) -> Tuple[Optional[str], str]:
        """
        Find template for event_type and channel (from DB or default fallbacks)
        and render subject and body safely.
        """
        # 1. Check DB template
        db_template = TemplateRepository.get_by_event_and_channel(db, event_type, channel)
        if db_template:
            subject = (
                cls.render_string(db_template.subject_template, context)
                if db_template.subject_template
                else None
            )
            body = cls.render_string(db_template.body_template, context)
            return subject, body

        # 2. Check canonical default templates
        key = (event_type, channel)
        if key in DEFAULT_TEMPLATES:
            tmpl = DEFAULT_TEMPLATES[key]
            subject = (
                cls.render_string(tmpl["subject"], context)
                if tmpl.get("subject")
                else None
            )
            body = cls.render_string(tmpl["body"], context)
            return subject, body

        # 3. Fallback generic text
        subject = f"Notification: {event_type.replace('_', ' ').title()}"
        body = f"You have an update regarding {event_type.replace('_', ' ').lower()}."
        return subject, body

