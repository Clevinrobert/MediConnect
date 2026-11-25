"""
Core Application Context Processors
Provides global context variables across all Django templates.
"""

def notification_context(request):
    """
    Supplies the authenticated user's unread notification count across all views.
    Defensively handles pending database migrations without throwing exceptions.
    """
    if hasattr(request, "user") and request.user.is_authenticated:
        try:
            from shared.services.notification_service import NotificationService
            count = NotificationService.get_unread_count(user_id=request.user.id)
            return {"unread_notifications_count": count}
        except Exception:
            return {"unread_notifications_count": 0}
    return {"unread_notifications_count": 0}


def microservice_urls_context(request):
    """
    Injects decoupled microservice API URLs into all frontend templates.
    Enables frontend components to communicate with backend microservices dynamically
    without hardcoding hostnames, IP addresses, or ports.
    """
    from django.conf import settings
    return {
        "IDENTITY_SERVICE_URL": getattr(settings, "IDENTITY_SERVICE_URL", "http://identity-service:8001"),
        "PATIENT_PROVIDER_SERVICE_URL": getattr(settings, "PATIENT_PROVIDER_SERVICE_URL", "http://patient-provider-service:8002"),
        "APPOINTMENT_SERVICE_URL": getattr(settings, "APPOINTMENT_SERVICE_URL", "http://appointment-service:8003"),
        "CLINICAL_SERVICE_URL": getattr(settings, "CLINICAL_SERVICE_URL", "http://clinical-service:8004"),
        "NOTIFICATION_SERVICE_URL": getattr(settings, "NOTIFICATION_SERVICE_URL", "http://notification-service:8005"),
        "TELEHEALTH_SERVICE_URL": getattr(settings, "TELEHEALTH_SERVICE_URL", "http://telehealth-service:8006"),
        "BILLING_SERVICE_URL": getattr(settings, "BILLING_SERVICE_URL", "http://billing-service:8007"),
    }

