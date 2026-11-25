"""
In-App Notification API Endpoints.
Allows authenticated users to view, count, mark read, and manage notifications.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user
from app.core.exceptions import NotFoundException, ForbiddenException
from app.services.notification_service import NotificationService
from app.schemas.notification import (
    NotificationResponse,
    NotificationListResponse,
    UnreadCountResponse,
    MarkReadResponse,
    BulkMarkReadResponse,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    is_read: Optional[bool] = Query(None, description="Filter by read status"),
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    limit: int = Query(50, ge=1, le=100, description="Items per page"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List in-app notifications for the authenticated user."""
    user_id = int(current_user["user_id"])
    items, total, unread_count = NotificationService.list_user_notifications(
        db,
        user_id=user_id,
        is_read=is_read,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )
    return NotificationListResponse(
        items=items,
        total=total,
        unread_count=unread_count,
        limit=limit,
        offset=offset,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
def get_unread_count(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the count of unread notifications for the authenticated user."""
    user_id = int(current_user["user_id"])
    count = NotificationService.get_unread_count(db, user_id=user_id)
    return UnreadCountResponse(unread_count=count)


@router.patch("/read-all", response_model=BulkMarkReadResponse)
def mark_all_read(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark all unread notifications as read for the authenticated user."""
    user_id = int(current_user["user_id"])
    marked = NotificationService.mark_all_as_read(db, user_id=user_id)
    return BulkMarkReadResponse(marked_count=marked)


@router.get("/{notification_id}", response_model=NotificationResponse)
def get_notification(
    notification_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a specific notification by ID."""
    user_id = int(current_user["user_id"])
    is_admin = current_user.get("role") in ("admin", "superuser")

    notification = NotificationService.get_notification(db, notification_id)
    if not notification:
        raise NotFoundException(f"Notification {notification_id} not found")

    if notification.user_id != user_id and not is_admin:
        raise ForbiddenException("Access denied to notification")

    return notification


@router.patch("/{notification_id}/read", response_model=MarkReadResponse)
def mark_notification_read(
    notification_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark a specific notification as read."""
    user_id = int(current_user["user_id"])
    notification = NotificationService.mark_as_read(
        db, notification_id=notification_id, user_id=user_id
    )
    if not notification:
        raise NotFoundException(f"Notification {notification_id} not found or unauthorized")

    return MarkReadResponse(
        id=notification.id,
        is_read=notification.is_read,
        read_at=notification.read_at,
    )


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(
    notification_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a specific notification."""
    user_id = int(current_user["user_id"])
    deleted = NotificationService.delete_notification(
        db, notification_id=notification_id, user_id=user_id
    )
    if not deleted:
        raise NotFoundException(f"Notification {notification_id} not found or unauthorized")
    return None

