"""
Model registry exports for Notification Service.
"""

from app.db.session import Base
from app.models.external import User, PK_BIGINT
from app.models.notification import Notification
from app.models.preference import NotificationPreference
from app.models.template import NotificationTemplate
from app.models.delivery_attempt import (
    NotificationDeliveryAttempt,
    DeliveryStatusEnum,
)
from app.models.consumed_event import ConsumedEvent

__all__ = [
    "Base",
    "User",
    "PK_BIGINT",
    "Notification",
    "NotificationPreference",
    "NotificationTemplate",
    "NotificationDeliveryAttempt",
    "DeliveryStatusEnum",
    "ConsumedEvent",
]

