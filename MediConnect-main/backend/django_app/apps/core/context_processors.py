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

