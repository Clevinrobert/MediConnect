"""
Schema exports for Notification Service.
"""

from app.schemas.notification import (
    NotificationBase,
    NotificationCreate,
    NotificationResponse,
    NotificationListResponse,
    UnreadCountResponse,
    MarkReadResponse,
    BulkMarkReadResponse,
)
from app.schemas.preference import (
    PreferenceItem,
    PreferenceUpdate,
    PreferenceResponse,
    UserPreferencesResponse,
)
from app.schemas.template import (
    TemplateBase,
    TemplateCreate,
    TemplateUpdate,
    TemplateResponse,
    TemplateRenderRequest,
    TemplateRenderResponse,
)
from app.schemas.delivery import (
    DeliveryAttemptResponse,
    RetryNotificationRequest,
    FailedDeliveryResponse,
)
from app.schemas.event import (
    EventIngestRequest,
    EventIngestResponse,
)

__all__ = [
    "NotificationBase",
    "NotificationCreate",
    "NotificationResponse",
    "NotificationListResponse",
    "UnreadCountResponse",
    "MarkReadResponse",
    "BulkMarkReadResponse",
    "PreferenceItem",
    "PreferenceUpdate",
    "PreferenceResponse",
    "UserPreferencesResponse",
    "TemplateBase",
    "TemplateCreate",
    "TemplateUpdate",
    "TemplateResponse",
    "TemplateRenderRequest",
    "TemplateRenderResponse",
    "DeliveryAttemptResponse",
    "RetryNotificationRequest",
    "FailedDeliveryResponse",
    "EventIngestRequest",
    "EventIngestResponse",
]

