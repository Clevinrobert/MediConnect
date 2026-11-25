"""
Repository for Telehealth Sessions.
"""

from typing import Optional, List, Tuple
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_
from app.models.telehealth_session import TelehealthSession, TelehealthStatusEnum


class SessionRepository:
    """Data access methods for TelehealthSession."""

    @staticmethod
    def get_by_id(db: Session, session_id: int) -> Optional[TelehealthSession]:
        return db.get(TelehealthSession, session_id)

    @staticmethod
    def get_by_uuid(db: Session, session_uuid: str) -> Optional[TelehealthSession]:
        stmt = select(TelehealthSession).where(TelehealthSession.session_uuid == session_uuid)
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_by_appointment_id(db: Session, appointment_id: int) -> Optional[TelehealthSession]:
        stmt = select(TelehealthSession).where(TelehealthSession.appointment_id == appointment_id)
        return db.execute(stmt).scalars().first()

    @staticmethod
    def create(db: Session, session: TelehealthSession) -> TelehealthSession:
        db.add(session)
        db.flush()
        db.refresh(session)
        return session

    @staticmethod
    def list_sessions(
        db: Session,
        patient_id: Optional[int] = None,
        doctor_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[TelehealthSession], int]:
        stmt = select(TelehealthSession)
        count_stmt = select(func.count(TelehealthSession.id))

        if patient_id is not None:
            stmt = stmt.where(TelehealthSession.patient_id == patient_id)
            count_stmt = count_stmt.where(TelehealthSession.patient_id == patient_id)

        if doctor_id is not None:
            stmt = stmt.where(TelehealthSession.doctor_id == doctor_id)
            count_stmt = count_stmt.where(TelehealthSession.doctor_id == doctor_id)

        if status:
            stmt = stmt.where(TelehealthSession.status == status)
            count_stmt = count_stmt.where(TelehealthSession.status == status)

        total = db.execute(count_stmt).scalar() or 0
        stmt = stmt.order_by(TelehealthSession.scheduled_start_at.desc()).offset(offset).limit(limit)
        items = list(db.execute(stmt).scalars().all())

        return items, total

    @staticmethod
    def update_status(
        db: Session,
        session_id: int,
        status: str,
        actual_start_at: Optional[datetime] = None,
        actual_end_at: Optional[datetime] = None,
    ) -> Optional[TelehealthSession]:
        session = db.get(TelehealthSession, session_id)
        if not session:
            return None

        session.status = status
        if actual_start_at:
            session.actual_start_at = actual_start_at
        if actual_end_at:
            session.actual_end_at = actual_end_at

        db.flush()
        db.refresh(session)
        return session

