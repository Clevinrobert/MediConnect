"""
Meeting Provider Webhooks API Endpoint.
Processes signed webhook callbacks from external video backends with
persistent deduplication, constant-time HMAC validation, and replay protection.
"""

import json
import hashlib
from datetime import datetime, timezone
from fastapi import APIRouter, Header, Request, HTTPException, status, Depends
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.db.session import get_db
from app.providers import get_meeting_provider
from app.models.webhook_event import TelehealthWebhookEvent
from app.models.telehealth_session import TelehealthSession, TelehealthStatusEnum
from app.models.session_event import SessionEventTypeEnum
from app.repositories.webhook_repository import TelehealthWebhookRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.event_repository import EventRepository
from app.core.logging import logger

router = APIRouter(prefix="/webhooks", tags=["Provider Webhooks"])


@router.post("/{provider}")
async def handle_provider_webhook(
    provider: str,
    request: Request,
    x_provider_signature: str = Header(None, alias="X-Provider-Signature"),
    db: Session = Depends(get_db),
):
    """
    Verify and process external meeting provider webhook with:
    1. Constant-time HMAC signature verification.
    2. Replay protection and persistent event deduplication.
    3. Safe session lifecycle state updates.
    """
    body_bytes = await request.body()
    meeting_provider = get_meeting_provider()

    # 1. Constant-time signature verification
    if not meeting_provider.verify_webhook_signature(x_provider_signature, body_bytes):
        logger.warning(f"Rejected invalid webhook signature from provider '{provider}'")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid provider webhook signature",
        )

    # 2. Parse JSON payload
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload")

    event_name = payload.get("event") or payload.get("event_type") or "unknown"
    session_uuid = payload.get("session_uuid") or payload.get("room_id")

    # 3. Resolve event ID (explicit ID or deterministic payload fingerprint for replay protection)
    event_id = (
        payload.get("event_id")
        or payload.get("id")
        or request.headers.get("X-Event-ID")
    )
    if not event_id:
        fingerprint_content = f"{provider}:{event_name}:{session_uuid}:{body_bytes.decode('utf-8', errors='ignore')}"
        event_id = f"evt_fp_{hashlib.sha256(fingerprint_content.encode('utf-8')).hexdigest()[:24]}"

    # 4. Persistent deduplication check
    repo = TelehealthWebhookRepository(db)
    existing_event = repo.get_by_provider_and_event_id(provider, event_id)
    if existing_event:
        logger.info(f"Duplicate webhook event '{event_id}' from provider '{provider}' ignored.")
        return {
            "status": "duplicate",
            "provider": provider,
            "event_id": event_id,
            "received": True,
            "duplicate": True,
        }

    # 5. Pre-register webhook event in DB
    webhook_record = TelehealthWebhookEvent(
        event_id=event_id,
        provider=provider,
        event_type=event_name,
        session_uuid=session_uuid,
        payload_json=json.dumps(payload),
        processing_status="received",
    )
    try:
        webhook_record = repo.create(webhook_record)
    except IntegrityError:
        db.rollback()
        return {
            "status": "duplicate",
            "provider": provider,
            "event_id": event_id,
            "received": True,
            "duplicate": True,
        }

    # 6. Process lifecycle events
    try:
        normalized_event = event_name.lower().replace("_", ".")
        if normalized_event in ("session.ended", "meeting.ended"):
            if session_uuid:
                session = SessionRepository.get_by_uuid(db, session_uuid)
                if session and session.status in (
                    TelehealthStatusEnum.IN_PROGRESS.value,
                    TelehealthStatusEnum.READY.value,
                    TelehealthStatusEnum.WAITING.value,
                    TelehealthStatusEnum.SCHEDULED.value,
                ):
                    session.status = TelehealthStatusEnum.COMPLETED.value
                    session.actual_end_at = datetime.now(timezone.utc)
                    db.add(session)
                    EventRepository.record_event(
                        db=db,
                        session_id=session.id,
                        event_type=SessionEventTypeEnum.SESSION_ENDED.value,
                        actor_id=0,
                        metadata={"source": "webhook", "provider": provider, "event_id": event_id},
                    )
                    db.commit()

        elif normalized_event in ("participant.joined",):
            if session_uuid:
                session = SessionRepository.get_by_uuid(db, session_uuid)
                if session:
                    actor_id = payload.get("user_id", 0)
                    EventRepository.record_event(
                        db=db,
                        session_id=session.id,
                        event_type=SessionEventTypeEnum.PARTICIPANT_JOINED.value,
                        actor_id=actor_id,
                        metadata={"source": "webhook", "provider": provider, "event_id": event_id},
                    )
                    db.commit()

        elif normalized_event in ("participant.left",):
            if session_uuid:
                session = SessionRepository.get_by_uuid(db, session_uuid)
                if session:
                    actor_id = payload.get("user_id", 0)
                    EventRepository.record_event(
                        db=db,
                        session_id=session.id,
                        event_type=SessionEventTypeEnum.PARTICIPANT_LEFT.value,
                        actor_id=actor_id,
                        metadata={"source": "webhook", "provider": provider, "event_id": event_id},
                    )
                    db.commit()

        repo.mark_processed(webhook_record, status="processed")
    except Exception as exc:
        logger.error(f"Error processing webhook event '{event_id}': {exc}")
        repo.mark_processed(webhook_record, status="failed", error_message=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process webhook event",
        )

    logger.info(f"Accepted and processed webhook '{event_name}' (ID: {event_id}) for session '{session_uuid}'")
    return {
        "status": "processed",
        "provider": provider,
        "event_id": event_id,
        "event": event_name,
    }
