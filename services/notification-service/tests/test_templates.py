"""
Tests for Notification Templates, RBAC, and Anti-Injection Safe Rendering.
"""

from fastapi.testclient import TestClient
from app.services.template_service import TemplateService


def test_template_admin_rbac(client: TestClient, patient_headers, admin_headers):
    # Non-admin cannot create template
    resp = client.post(
        "/api/v1/templates",
        headers=patient_headers,
        json={
            "name": "unauthorized_template",
            "event_type": "TEST",
            "channel": "in_app",
            "body_template": "Hello {name}",
        },
    )
    assert resp.status_code == 403

    # Admin can create template
    admin_resp = client.post(
        "/api/v1/templates",
        headers=admin_headers,
        json={
            "name": "custom_appointment_reminder",
            "event_type": "APPOINTMENT_REMINDER",
            "channel": "email",
            "subject_template": "Reminder for {appointment_date}",
            "body_template": "Dear {patient_name}, you have a visit on {appointment_date}.",
        },
    )
    assert admin_resp.status_code == 201
    assert admin_resp.json()["name"] == "custom_appointment_reminder"


def test_anti_injection_html_escaping():
    # Context with malicious script tag
    malicious_context = {
        "patient_name": "<script>alert('xss')</script>John",
        "appointment_date": "2026-12-01",
    }
    rendered = TemplateService.render_string("Hello {patient_name} on {appointment_date}", malicious_context)
    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;John" in rendered


def test_clinical_privacy_invariant():
    # Attempt to inject private clinical fields into notification template
    sensitive_context = {
        "patient_name": "Alice",
        "diagnosis": "Severe Chronic Condition X",
        "medication_name": "Prozac 50mg",
        "dosage": "50mg daily",
        "prescription_id": "RX-9999",
    }

    # Verify sanitize drops forbidden clinical fields
    sanitized = TemplateService.sanitize_context(sensitive_context)
    assert "diagnosis" not in sanitized
    assert "medication_name" not in sanitized
    assert "dosage" not in sanitized
    assert sanitized["prescription_id"] == "RX-9999"

    # Rendering message with forbidden fields must NOT reveal them
    template = "Prescription #{prescription_id} issued. Diagnosis: {diagnosis} Meds: {medication_name}"
    rendered = TemplateService.render_string(template, sensitive_context)
    assert "Severe Chronic Condition X" not in rendered
    assert "Prozac" not in rendered
    assert "Prescription #RX-9999" in rendered

