"""
Repository exports for Notification Service.
"""

from app.repositories.notification_repository import NotificationRepository
from app.repositories.preference_repository import PreferenceRepository
from app.repositories.template_repository import TemplateRepository
from app.repositories.delivery_repository import DeliveryRepository

__all__ = [
    "NotificationRepository",
    "PreferenceRepository",
    "TemplateRepository",
    "DeliveryRepository",
]

