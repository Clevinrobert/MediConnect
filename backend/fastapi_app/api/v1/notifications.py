"""
Notifications API Endpoints
REST endpoints for in-app notification alerts, unread counts, and read status management.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from dependencies.auth import get_current_user
from shared.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationResponseSchema(BaseModel):
    id: int
    title: str
    message: str
    event_type: str
    resource_type: Optional[str] = ""
    resource_id: Optional[str] = ""
    deduplication_key: Optional[str] = None
    is_read: bool
    created_at: Optional[str] = None
    read_at: Optional[str] = None
    action_url: Optional[str] = ""


class PaginatedNotificationResponseSchema(BaseModel):
    items: List[NotificationResponseSchema]
    total: int
    page: int
    page_size: int
    total_pages: int
    table_ready: bool


class UnreadCountSchema(BaseModel):
    unread_count: int


@router.get("", response_model=PaginatedNotificationResponseSchema)
def list_my_notifications(
    unread_only: bool = Query(False),
    event_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
):
    """
    Retrieves paginated notifications for the currently authenticated user.
    Enforces that users can only access their own notifications.
    """
    res = NotificationService.list_notifications(
        user_id=current_user["id"],
        unread_only=unread_only,
        event_type=event_type,
        page=page,
        page_size=page_size
    )
    return res


@router.get("/unread-count", response_model=UnreadCountSchema)
def get_unread_count(
    current_user: dict = Depends(get_current_user)
):
    """Returns number of unread notifications for badge display."""
    count = NotificationService.get_unread_count(current_user["id"])
    return {"unread_count": count}


@router.patch("/{notification_id}/read")
@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: dict = Depends(get_current_user)
):
    """Marks a single notification as read. Enforces recipient ownership."""
    success = NotificationService.mark_as_read(notification_id, current_user["id"])
    if not success:
        # Check if table is not ready or notification does not belong to user
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found or access denied."
        )
    return {"status": "ok", "message": "Marked as read"}


@router.patch("/read-all")
@router.post("/read-all")
def mark_all_notifications_read(
    current_user: dict = Depends(get_current_user)
):
    """Marks all unread notifications for the authenticated user as read."""
    count = NotificationService.mark_all_as_read(current_user["id"])
    return {"status": "ok", "marked_count": count}
