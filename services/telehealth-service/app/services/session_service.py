"""
Core Telehealth Session Domain Service.
Manages session lifecycle, meeting provider interactions, participant authorization, and notifications.
"""

import uuid
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Tuple, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.exceptions import (
    NotFoundException,
    ForbiddenException,
    BadRequestException,
    ConflictException,
)
from app.models.telehealth_session import TelehealthSession, TelehealthStatusEnum
from app.models.session_participant import ParticipantRoleEnum
from app.models.session_event import SessionEventTypeEnum
from app.repositories.session_repository import SessionRepository
from app.repositories.participant_repository import ParticipantRepository
from app.repositories.event_repository import EventRepository
from app.providers import get_meeting_provider, ParticipantAccess
from app.services.appointment_client import AppointmentServiceClient
from app.services.notification_client import NotificationServiceClient

logger = logging.getLogger(__name__)


class SessionService:
    """Business logic for telehealth video consultations."""

    appointment_client = AppointmentServiceClient()
    notification_client = NotificationServiceClient()

    @classmethod
    async def create_session(
        cls,
        db: Session,
        appointment_id: int,
        creator_id: int,
        creator_roles: List[str],
        scheduled_start_at: Optional[datetime] = None,
        scheduled_end_at: Optional[datetime] = None,
        appointment_override: Optional[Dict[str, Any]] = None,
    ) -> TelehealthSession:
        """
        Idempotently create a video consultation session linked to an appointment.
        Validates appointment eligibility and assigned participants.
        """
        # 1. Check idempotency: does a session already exist for this appointment?
        existing = SessionRepository.get_by_appointment_id(db, appointment_id)
        if existing:
            logger.info(f"Idempotent: Returning existing session {existing.session_uuid} for appointment {appointment_id}")
            return existing

        # 2. Validate appointment with Appointment Service (or test override)
        appt_data = appointment_override
        if not appt_data:
            appt_data = await cls.appointment_client.get_appointment(appointment_id)

        if not appt_data:
            raise NotFoundException(f"Appointment {appointment_id} does not exist or could not be validated")

        appt_status = str(appt_data.get("status", "")).upper()
        if appt_status in ("CANCELLED", "COMPLETED"):
            raise BadRequestException(f"Cannot schedule telehealth session for {appt_status} appointment")

        patient_id = appt_data.get("patient_id")
        doctor_id = appt_data.get("doctor_id")

        if not patient_id or not doctor_id:
            raise BadRequestException("Appointment is missing required patient or doctor assignments")

        # 3. Time validation
        start_at = scheduled_start_at or datetime.now(timezone.utc)
        end_at = scheduled_end_at or (start_at + timedelta(minutes=45))

        # 4. Meeting provider creation
        session_uuid = str(uuid.uuid4())
        provider = get_meeting_provider()
        meeting_info = await provider.create_meeting(
            session_uuid=session_uuid,
            title=f"Telehealth Consultation #{appointment_id}",
            scheduled_start=start_at,
            scheduled_end=end_at,
        )

        # 5. Persist session
        session = TelehealthSession(
            session_uuid=session_uuid,
            appointment_id=appointment_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            provider="mock",
            provider_room_id=meeting_info.room_id,
            meeting_url=meeting_info.meeting_url,
            status=TelehealthStatusEnum.SCHEDULED.value,
            scheduled_start_at=start_at,
            scheduled_end_at=end_at,
            created_by_id=creator_id,
        )

        try:
            session = SessionRepository.create(db, session)
            # Record creation event
            EventRepository.record_event(
                db=db,
                session_id=session.id,
                event_type=SessionEventTypeEnum.SESSION_CREATED.value,
                actor_id=creator_id,
                metadata={"room_id": meeting_info.room_id},
            )
            from app.models.outbox import OutboxEvent
            outbox_ev = OutboxEvent(
                event_type="telehealth.session.scheduled",
                aggregate_type="telehealth_session",
                aggregate_id=str(session.session_uuid),
                payload={
                    "user_id": patient_id,
                    "recipient_id": patient_id,
                    "title": "Video Consultation Scheduled",
                    "message": f"Your telehealth session is scheduled for {start_at.strftime('%Y-%m-%d %H:%M')}.",
                    "session_id": session.id,
                    "session_uuid": session.session_uuid,
                    "appointment_id": appointment_id,
                },
            )
            db.add(outbox_ev)
            db.commit()
            db.refresh(session)
        except IntegrityError:
            db.rollback()
            existing_after_race = SessionRepository.get_by_appointment_id(db, appointment_id)
            if existing_after_race:
                return existing_after_race
            raise

        # 6. Notify patient and doctor via Notification Service
        await cls.notification_client.emit_event(
            event_type="TELEHEALTH_SESSION_SCHEDULED",
            user_id=patient_id,
            title="Video Consultation Scheduled",
            message=f"Your telehealth session is scheduled for {start_at.strftime('%Y-%m-%d %H:%M')}.",
            resource_id=session.session_uuid,
            deduplication_key=f"telehealth-{session.id}-scheduled",
            payload={"appointment_id": appointment_id, "start_time": str(start_at)},
        )

        return session

    @classmethod
    def get_session(
        cls,
        db: Session,
        session_id_or_uuid: str,
        user_id: int,
        user_roles: List[str],
    ) -> TelehealthSession:
        """Retrieve session enforcing RBAC isolation."""
        if session_id_or_uuid.isdigit():
            session = SessionRepository.get_by_id(db, int(session_id_or_uuid))
        else:
            session = SessionRepository.get_by_uuid(db, session_id_or_uuid)

        if not session:
            raise NotFoundException(f"Telehealth session '{session_id_or_uuid}' not found")

        # RBAC Check
        is_admin = any(r.upper() in ("ADMIN", "SUPERUSER") for r in user_roles)
        if not is_admin:
            is_patient = session.patient_id == user_id
            is_doctor = session.doctor_id == user_id
            if not is_patient and not is_doctor:
                raise ForbiddenException("Access denied: You are not an assigned participant in this session")

        return session

    @classmethod
    def list_sessions(
        cls,
        db: Session,
        user_id: int,
        user_roles: List[str],
        status_filter: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[TelehealthSession], int]:
        """List sessions visible to caller based on role."""
        is_admin = any(r.upper() in ("ADMIN", "SUPERUSER") for r in user_roles)
        is_doctor = any(r.upper() == "DOCTOR" for r in user_roles)
        is_patient = any(r.upper() == "PATIENT" for r in user_roles)

        if is_admin:
            return SessionRepository.list_sessions(db, status=status_filter, limit=limit, offset=offset)
        elif is_doctor:
            return SessionRepository.list_sessions(db, doctor_id=user_id, status=status_filter, limit=limit, offset=offset)
        elif is_patient:
            return SessionRepository.list_sessions(db, patient_id=user_id, status=status_filter, limit=limit, offset=offset)
        return [], 0

    @classmethod
    async def join_session(
        cls,
        db: Session,
        session_id_or_uuid: str,
        user_id: int,
        user_roles: List[str],
    ) -> ParticipantAccess:
        """
        Validate caller and issue short-lived meeting access credentials.
        Transitions session to READY or IN_PROGRESS.
        """
        session = cls.get_session(db, session_id_or_uuid, user_id, user_roles)

        if session.status in (TelehealthStatusEnum.CANCELLED.value, TelehealthStatusEnum.COMPLETED.value, TelehealthStatusEnum.EXPIRED.value):
            raise BadRequestException(f"Cannot join {session.status} session")

        # Determine participant role
        is_admin = any(r.upper() in ("ADMIN", "SUPERUSER") for r in user_roles)
        if session.doctor_id == user_id:
            role = ParticipantRoleEnum.DOCTOR.value
        elif session.patient_id == user_id:
            role = ParticipantRoleEnum.PATIENT.value
        elif is_admin:
            role = ParticipantRoleEnum.ADMIN.value
        else:
            raise ForbiddenException("Access denied: Participant not assigned to this consultation")

        # Generate provider access
        provider = get_meeting_provider()
        access = await provider.generate_participant_access(
            room_id=session.provider_room_id,
            user_id=user_id,
            role=role,
        )

        # Update participant record
        participant = ParticipantRepository.get_or_create(db, session.id, user_id, role)
        ParticipantRepository.mark_joined(db, participant.id)

        # Lifecycle update
        now = datetime.now(timezone.utc)
        if session.status in (TelehealthStatusEnum.SCHEDULED.value, TelehealthStatusEnum.READY.value):
            session.status = TelehealthStatusEnum.IN_PROGRESS.value
            if not session.actual_start_at:
                session.actual_start_at = now

        # Record join event
        EventRepository.record_event(
            db=db,
            session_id=session.id,
            event_type=SessionEventTypeEnum.PARTICIPANT_JOINED.value,
            actor_id=user_id,
            metadata={"role": role},
        )
        db.commit()
        db.refresh(session)

        return access

    @classmethod
    async def leave_session(
        cls,
        db: Session,
        session_id_or_uuid: str,
        user_id: int,
        user_roles: List[str],
    ) -> None:
        """Record participant departure."""
        session = cls.get_session(db, session_id_or_uuid, user_id, user_roles)
        participant = ParticipantRepository.get_by_session_and_user(db, session.id, user_id)
        if participant:
            ParticipantRepository.mark_left(db, participant.id)
            EventRepository.record_event(
                db=db,
                session_id=session.id,
                event_type=SessionEventTypeEnum.PARTICIPANT_LEFT.value,
                actor_id=user_id,
            )
            db.commit()

    @classmethod
    async def end_session(
        cls,
        db: Session,
        session_id_or_uuid: str,
        user_id: int,
        user_roles: List[str],
    ) -> TelehealthSession:
        """End video consultation (Doctor or Admin only)."""
        session = cls.get_session(db, session_id_or_uuid, user_id, user_roles)

        is_doctor = session.doctor_id == user_id
        is_admin = any(r.upper() in ("ADMIN", "SUPERUSER") for r in user_roles)

        if not is_doctor and not is_admin:
            raise ForbiddenException("Only the assigned doctor or an administrator can end a telehealth session")

        provider = get_meeting_provider()
        await provider.end_meeting(session.provider_room_id)

        now = datetime.now(timezone.utc)
        session.status = TelehealthStatusEnum.COMPLETED.value
        session.actual_end_at = now

        EventRepository.record_event(
            db=db,
            session_id=session.id,
            event_type=SessionEventTypeEnum.SESSION_ENDED.value,
            actor_id=user_id,
        )
        db.commit()
        db.refresh(session)
        return session

    @classmethod
    async def cancel_session(
        cls,
        db: Session,
        session_id_or_uuid: str,
        user_id: int,
        user_roles: List[str],
        reason: Optional[str] = None,
    ) -> TelehealthSession:
        """Cancel scheduled session."""
        session = cls.get_session(db, session_id_or_uuid, user_id, user_roles)

        if session.status in (TelehealthStatusEnum.COMPLETED.value, TelehealthStatusEnum.CANCELLED.value):
            raise BadRequestException(f"Cannot cancel a {session.status} session")

        session.status = TelehealthStatusEnum.CANCELLED.value

        EventRepository.record_event(
            db=db,
            session_id=session.id,
            event_type=SessionEventTypeEnum.SESSION_CANCELLED.value,
            actor_id=user_id,
            metadata={"reason": reason or "Cancelled"},
        )
        from app.models.outbox import OutboxEvent
        outbox_ev = OutboxEvent(
            event_type="telehealth.session.cancelled",
            aggregate_type="telehealth_session",
            aggregate_id=str(session.session_uuid),
            payload={
                "user_id": session.patient_id,
                "recipient_id": session.patient_id,
                "title": "Video Consultation Cancelled",
                "message": "Your scheduled telehealth consultation has been cancelled.",
                "session_id": session.id,
                "session_uuid": session.session_uuid,
                "reason": reason or "Cancelled",
            },
        )
        db.add(outbox_ev)
        db.commit()
        db.refresh(session)

        # Notify participants
        await cls.notification_client.emit_event(
            event_type="TELEHEALTH_SESSION_CANCELLED",
            user_id=session.patient_id,
            title="Video Consultation Cancelled",
            message="Your scheduled telehealth consultation has been cancelled.",
            resource_id=session.session_uuid,
            deduplication_key=f"telehealth-{session.id}-cancelled",
            payload={"reason": reason or "Cancelled"},
        )

        return session

