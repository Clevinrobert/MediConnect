"""
User Notification Preferences API Endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user, require_role
from app.core.exceptions import ForbiddenException
from app.repositories.preference_repository import PreferenceRepository
from app.schemas.preference import (
    PreferenceUpdate,
    PreferenceResponse,
    UserPreferencesResponse,
)

router = APIRouter(prefix="/preferences", tags=["Preferences"])


@router.get("", response_model=UserPreferencesResponse)
def get_my_preferences(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get delivery preferences for the authenticated user."""
    user_id = int(current_user["user_id"])
    prefs = PreferenceRepository.get_user_preferences(db, user_id=user_id)
    return UserPreferencesResponse(user_id=user_id, preferences=prefs)


@router.put("", response_model=PreferenceResponse)
def update_preference(
    payload: PreferenceUpdate,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upsert delivery channel preference for the authenticated user."""
    user_id = int(current_user["user_id"])
    pref = PreferenceRepository.upsert_preference(
        db=db,
        user_id=user_id,
        channel=payload.channel,
        is_enabled=payload.is_enabled,
        event_type=payload.event_type,
        email_destination=payload.email_destination,
        phone_destination=payload.phone_destination,
    )
    db.commit()
    db.refresh(pref)
    return pref


@router.get("/{user_id}", response_model=UserPreferencesResponse)
def get_user_preferences_by_id(
    user_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get delivery preferences for specified user (Admin or self)."""
    curr_id = int(current_user["user_id"])
    is_admin = current_user.get("role") in ("admin", "superuser")

    if curr_id != user_id and not is_admin:
        raise ForbiddenException("Access denied to user preferences")

    prefs = PreferenceRepository.get_user_preferences(db, user_id=user_id)
    return UserPreferencesResponse(user_id=user_id, preferences=prefs)

