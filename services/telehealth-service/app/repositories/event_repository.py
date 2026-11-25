"""
Repository for Session Events.
"""

from typing import List, Optional
import json
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.session_event import SessionEvent


class EventRepository:
    """Data access methods for SessionEvent."""

    @staticmethod
    def record_event(
        db: Session,
        session_id: int,
        event_type: str,
        actor_id: int,
        metadata: Optional[dict] = None,
    ) -> SessionEvent:
        metadata_str = json.dumps(metadata) if metadata else None
        event = SessionEvent(
            session_id=session_id,
            event_type=event_type,
            actor_id=actor_id,
            event_metadata=metadata_str,
        )
        db.add(event)
        db.flush()
        db.refresh(event)
        return event

    @staticmethod
    def list_by_session(db: Session, session_id: int) -> List[SessionEvent]:
        stmt = (
            select(SessionEvent)
            .where(SessionEvent.session_id == session_id)
            .order_by(SessionEvent.created_at.asc())
        )
        return list(db.execute(stmt).scalars().all())

