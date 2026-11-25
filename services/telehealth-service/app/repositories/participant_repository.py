"""
Repository for Session Participants.
"""

from typing import Optional, List
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.session_participant import SessionParticipant, ConnectionStatusEnum


class ParticipantRepository:
    """Data access methods for SessionParticipant."""

    @staticmethod
    def get_by_session_and_user(
        db: Session, session_id: int, user_id: int
    ) -> Optional[SessionParticipant]:
        stmt = select(SessionParticipant).where(
            SessionParticipant.session_id == session_id,
            SessionParticipant.user_id == user_id,
        )
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_or_create(
        db: Session, session_id: int, user_id: int, participant_role: str
    ) -> SessionParticipant:
        participant = ParticipantRepository.get_by_session_and_user(db, session_id, user_id)
        if participant:
            return participant

        participant = SessionParticipant(
            session_id=session_id,
            user_id=user_id,
            participant_role=participant_role,
            connection_status=ConnectionStatusEnum.DISCONNECTED.value,
        )
        db.add(participant)
        db.flush()
        db.refresh(participant)
        return participant

    @staticmethod
    def mark_joined(db: Session, participant_id: int) -> Optional[SessionParticipant]:
        p = db.get(SessionParticipant, participant_id)
        if not p:
            return None
        p.connection_status = ConnectionStatusEnum.CONNECTED.value
        p.joined_at = datetime.now(timezone.utc)
        db.flush()
        db.refresh(p)
        return p

    @staticmethod
    def mark_left(db: Session, participant_id: int) -> Optional[SessionParticipant]:
        p = db.get(SessionParticipant, participant_id)
        if not p:
            return None
        p.connection_status = ConnectionStatusEnum.DISCONNECTED.value
        p.left_at = datetime.now(timezone.utc)
        db.flush()
        db.refresh(p)
        return p

    @staticmethod
    def list_by_session(db: Session, session_id: int) -> List[SessionParticipant]:
        stmt = (
            select(SessionParticipant)
            .where(SessionParticipant.session_id == session_id)
            .order_by(SessionParticipant.created_at.asc())
        )
        return list(db.execute(stmt).scalars().all())

