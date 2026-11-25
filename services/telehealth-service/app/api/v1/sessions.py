"""
Telehealth Video Consultation Sessions API Endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import get_current_user
from app.core.security import AuthenticatedPrincipal
from app.services.session_service import SessionService
from app.schemas.session import (
    SessionCreateRequest,
    SessionResponse,
    SessionListResponse,
    SessionJoinResponse,
    SessionCancelRequest,
)

router = APIRouter(prefix="/sessions", tags=["Telehealth Sessions"])


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionCreateRequest,
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a video consultation session linked to an appointment."""
    session = await SessionService.create_session(
        db=db,
        appointment_id=payload.appointment_id,
        creator_id=current_user.user_id,
        creator_roles=current_user.roles,
        scheduled_start_at=payload.scheduled_start_at,
        scheduled_end_at=payload.scheduled_end_at,
    )
    return session


@router.get("", response_model=SessionListResponse)
def list_sessions(
    status: Optional[str] = Query(None, description="Filter by session status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List sessions visible to caller."""
    items, total = SessionService.list_sessions(
        db=db,
        user_id=current_user.user_id,
        user_roles=current_user.roles,
        status_filter=status,
        limit=limit,
        offset=offset,
    )
    return SessionListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(
    session_id: str,
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get session details."""
    return SessionService.get_session(
        db=db,
        session_id_or_uuid=session_id,
        user_id=current_user.user_id,
        user_roles=current_user.roles,
    )


@router.post("/{session_id}/join", response_model=SessionJoinResponse)
async def join_session(
    session_id: str,
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Join video session and receive short-lived meeting access credentials."""
    access = await SessionService.join_session(
        db=db,
        session_id_or_uuid=session_id,
        user_id=current_user.user_id,
        user_roles=current_user.roles,
    )
    return SessionJoinResponse(
        session_uuid=session_id,
        room_id=access.room_id,
        meeting_url=access.meeting_url,
        participant_token=access.participant_token,
        token_expires_at=access.expires_at,
        participant_role=access.role,
    )


@router.post("/{session_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_session(
    session_id: str,
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record participant departure."""
    await SessionService.leave_session(
        db=db,
        session_id_or_uuid=session_id,
        user_id=current_user.user_id,
        user_roles=current_user.roles,
    )
    return None


@router.post("/{session_id}/end", response_model=SessionResponse)
async def end_session(
    session_id: str,
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """End session (Doctor or Admin only)."""
    return await SessionService.end_session(
        db=db,
        session_id_or_uuid=session_id,
        user_id=current_user.user_id,
        user_roles=current_user.roles,
    )


@router.post("/{session_id}/cancel", response_model=SessionResponse)
async def cancel_session(
    session_id: str,
    payload: Optional[SessionCancelRequest] = None,
    current_user: AuthenticatedPrincipal = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel scheduled session."""
    reason = payload.reason if payload else None
    return await SessionService.cancel_session(
        db=db,
        session_id_or_uuid=session_id,
        user_id=current_user.user_id,
        user_roles=current_user.roles,
        reason=reason,
    )

