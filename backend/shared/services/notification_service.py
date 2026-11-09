"""
Notification Service
Authoritative shared business logic for in-app and external user notifications.
Handles notification dispatch on appointment lifecycle, clinical consultation
completion, prescription availability, and unread badge tracking using Django ORM.
Supports MySQL 8.4-compatible deduplication via unique nullable deduplication_key.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from django.db import OperationalError, ProgrammingError, IntegrityError, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


class NotificationService:
    """Service layer managing user notification generation, retrieval, and status tracking."""

    @staticmethod
    def resolve_action_url(resource_type: str, resource_id: str) -> str:
        """Resolves target frontend routing URL based on notification resource type."""
        rt = (resource_type or "").strip().lower()
        if rt == "appointment":
            return "/patient/appointments/"
        elif rt == "consultation":
            return "/patient/history/"
        elif rt == "prescription":
            return "/patient/prescriptions/"
        return "/notifications/"

    @staticmethod
    def create_notification(
        user_id: int,
        title: str,
        message: str,
        event_type: str,
        resource_type: str = "",
        resource_id: str = "",
        deduplication_key: Optional[str] = None
    ) -> Optional[int]:
        """
        Creates an in-app notification record via Django ORM with MySQL-compatible deduplication.
        Handles IntegrityError from concurrent insertions outside the savepoint without breaking
        any outer transaction. Fails gracefully without raising if the table is unapplied.
        """
        from apps.core.models import Notification

        # 1. Fast in-memory lookup when a deduplication key is provided
        if deduplication_key:
            try:
                existing_id = Notification.objects.filter(
                    user_id=user_id,
                    deduplication_key=deduplication_key
                ).values_list("id", flat=True).first()
                if existing_id:
                    return existing_id
            except (OperationalError, ProgrammingError) as e:
                err = str(e)
                if "1146" in err or "doesn't exist" in err.lower() or "no such table" in err.lower():
                    logger.warning(
                        "[NotificationService] Missing table 'notifications' (migration 0006 pending DBA application). "
                        "Notification for user_id=%s, event=%s was not persisted.",
                        user_id, event_type
                    )
                else:
                    logger.warning("[NotificationService] Database error checking notification for user_id=%s: %s", user_id, err)
                return None
            except Exception as e:
                logger.error("[NotificationService] Unexpected error querying notification for user_id=%s: %s", user_id, e, exc_info=True)
                return None

        # 2. Insert notification inside an isolated atomic savepoint
        try:
            with transaction.atomic():
                notif = Notification.objects.create(
                    user_id=user_id,
                    title=title.strip(),
                    message=message.strip(),
                    event_type=event_type.strip(),
                    resource_type=resource_type,
                    resource_id=str(resource_id),
                    deduplication_key=deduplication_key,
                    is_read=False
                )
                return notif.id
        except IntegrityError:
            # Concurrent duplicate insert race condition:
            # The savepoint inside transaction.atomic() was cleanly rolled back.
            # Enclosing transaction (if any) is completely intact and unbroken.
            # Retrieve and return the record inserted by the concurrent request:
            if deduplication_key:
                try:
                    return Notification.objects.filter(
                        user_id=user_id,
                        deduplication_key=deduplication_key
                    ).values_list("id", flat=True).first()
                except Exception:
                    return None
            return None
        except (OperationalError, ProgrammingError) as e:
            err = str(e)
            if "1146" in err or "doesn't exist" in err.lower() or "no such table" in err.lower():
                logger.warning(
                    "[NotificationService] Missing table 'notifications' (migration 0006 pending DBA application). "
                    "Notification for user_id=%s, event=%s was not persisted.",
                    user_id, event_type
                )
            else:
                logger.warning("[NotificationService] Database error creating notification for user_id=%s: %s", user_id, err)
            return None
        except Exception as e:
            logger.error("[NotificationService] Unexpected error creating notification for user_id=%s: %s", user_id, e, exc_info=True)
            return None

    @staticmethod
    def list_notifications(
        user_id: int,
        unread_only: bool = False,
        event_type: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Lists paginated notifications for an authenticated user using Django ORM.
        Supports filtering by unread status and event type.
        """
        if limit is not None and limit > 0:
            page_size = limit

        page = max(1, page)
        page_size = min(max(1, page_size), 100)

        try:
            from apps.core.models import Notification
            qs = Notification.objects.filter(user_id=user_id)
            if unread_only:
                qs = qs.filter(is_read=False)
            if event_type:
                qs = qs.filter(event_type=event_type.strip())

            total = qs.count()
            total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
            offset = (page - 1) * page_size
            records = qs.order_by("-created_at")[offset : offset + page_size]

            items = []
            for n in records:
                items.append({
                    "id": n.id,
                    "title": n.title,
                    "message": n.message,
                    "event_type": n.event_type,
                    "resource_type": n.resource_type,
                    "resource_id": n.resource_id,
                    "deduplication_key": getattr(n, "deduplication_key", None),
                    "is_read": n.is_read,
                    "created_at": n.created_at.isoformat() if n.created_at else None,
                    "read_at": n.read_at.isoformat() if n.read_at else None,
                    "action_url": NotificationService.resolve_action_url(n.resource_type, n.resource_id),
                })

            return {
                "items": items,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "table_ready": True
            }
        except (OperationalError, ProgrammingError) as e:
            err = str(e)
            if "1146" in err or "doesn't exist" in err.lower() or "no such table" in err.lower():
                logger.warning(
                    "[NotificationService] Missing table 'notifications' (migration 0006 pending DBA application). "
                    "Returning empty notification list for user_id=%s.", user_id
                )
            else:
                logger.warning("[NotificationService] Database error listing notifications for user_id=%s: %s", user_id, err)
            return {
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
                "table_ready": False
            }
        except Exception as e:
            logger.error("[NotificationService] Unexpected error listing notifications for user_id=%s: %s", user_id, e, exc_info=True)
            return {
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
                "table_ready": False
            }

    @staticmethod
    def get_unread_count(user_id: int) -> int:
        """Returns the number of unread notifications for a user using Django ORM."""
        try:
            from apps.core.models import Notification
            return Notification.objects.filter(user_id=user_id, is_read=False).count()
        except (OperationalError, ProgrammingError) as e:
            err = str(e)
            if "1146" in err or "doesn't exist" in err.lower() or "no such table" in err.lower():
                logger.debug(
                    "[NotificationService] Table 'notifications' is unapplied. Unread count returning 0 for user_id=%s.", user_id
                )
            else:
                logger.warning("[NotificationService] Database error fetching unread count for user_id=%s: %s", user_id, err)
            return 0
        except Exception as e:
            logger.error("[NotificationService] Unexpected error fetching unread count for user_id=%s: %s", user_id, e, exc_info=True)
            return 0

    @staticmethod
    def mark_as_read(notification_id: int, user_id: int) -> bool:
        """Marks a single notification as read using Django ORM with recipient ownership verification."""
        try:
            from apps.core.models import Notification
            updated = Notification.objects.filter(
                id=notification_id,
                user_id=user_id
            ).update(is_read=True, read_at=timezone.now())
            return updated > 0
        except (OperationalError, ProgrammingError) as e:
            logger.warning("[NotificationService] Database error marking notification %s read: %s", notification_id, e)
            return False
        except Exception as e:
            logger.error("[NotificationService] Unexpected error marking notification %s read: %s", notification_id, e, exc_info=True)
            return False

    @staticmethod
    def mark_all_as_read(user_id: int) -> int:
        """Marks all unread notifications for a user as read using Django ORM."""
        try:
            from apps.core.models import Notification
            return Notification.objects.filter(
                user_id=user_id,
                is_read=False
            ).update(is_read=True, read_at=timezone.now())
        except (OperationalError, ProgrammingError) as e:
            logger.warning("[NotificationService] Database error marking all notifications read for user_id=%s: %s", user_id, e)
            return 0
        except Exception as e:
            logger.error("[NotificationService] Unexpected error marking all notifications read for user_id=%s: %s", user_id, e, exc_info=True)
            return 0

    # -------------------------------------------------------------------------
    # High-level event triggers (Idempotent & non-blocking)
    # Strictly respect patient privacy — NO confidential clinical details
    # -------------------------------------------------------------------------

    @classmethod
    def notify_appointment_booked(cls, appointment_id: int):
        """Notifies patient and attending doctor of a new appointment booking."""
        try:
            from apps.core.models import Appointment
            apt = Appointment.objects.select_related("patient__user", "doctor__user").filter(id=appointment_id).first()
            if not apt:
                return

            p_user = apt.patient.user if apt.patient else None
            d_user = apt.doctor.user if apt.doctor else None
            event_key = f"APPOINTMENT_BOOKED:{apt.id}"

            # Operational notification for Patient (no clinical notes disclosed)
            if p_user:
                doc_name = f"Dr. {d_user.username}" if d_user else "your attending doctor"
                cls.create_notification(
                    user_id=p_user.id,
                    title="Appointment Scheduled",
                    message=f"Your appointment with {doc_name} has been scheduled for {apt.appointment_date} at {apt.start_time.strftime('%H:%M')}.",
                    event_type="APPOINTMENT_BOOKED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=event_key
                )

            # Operational notification for Doctor
            if d_user:
                pat_name = p_user.username if p_user else f"Patient #{apt.patient_id}"
                cls.create_notification(
                    user_id=d_user.id,
                    title="New Appointment Scheduled",
                    message=f"Patient {pat_name} has booked an appointment for {apt.appointment_date} at {apt.start_time.strftime('%H:%M')}.",
                    event_type="APPOINTMENT_BOOKED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=event_key
                )
        except Exception as e:
            logger.warning("[NotificationService] notify_appointment_booked error: %s", e)

    @classmethod
    def notify_appointment_confirmed(cls, appointment_id: int):
        """Notifies patient that their appointment has been confirmed."""
        try:
            from apps.core.models import Appointment
            apt = Appointment.objects.select_related("patient__user", "doctor__user").filter(id=appointment_id).first()
            if apt and apt.patient and apt.patient.user:
                doc_name = f"Dr. {apt.doctor.user.username}" if apt.doctor and apt.doctor.user else "your physician"
                event_key = f"APPOINTMENT_CONFIRMED:{apt.id}"
                cls.create_notification(
                    user_id=apt.patient.user.id,
                    title="Appointment Confirmed",
                    message=f"Your appointment on {apt.appointment_date} at {apt.start_time.strftime('%H:%M')} with {doc_name} has been officially confirmed.",
                    event_type="APPOINTMENT_CONFIRMED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=event_key
                )
        except Exception as e:
            logger.warning("[NotificationService] notify_appointment_confirmed error: %s", e)

    @classmethod
    def notify_appointment_rescheduled(
        cls,
        appointment_id: int,
        new_date: str,
        new_time: str,
        deduplication_key: Optional[str] = None
    ):
        """
        Notifies patient and doctor of rescheduled visit.
        Uses audit-linked deduplication_key to uniquely identify this specific rescheduling occurrence.
        """
        try:
            from apps.core.models import Appointment
            apt = Appointment.objects.select_related("patient__user", "doctor__user").filter(id=appointment_id).first()
            if not apt:
                return

            if apt.patient and apt.patient.user:
                doc_name = f"Dr. {apt.doctor.user.username}" if apt.doctor and apt.doctor.user else "your doctor"
                cls.create_notification(
                    user_id=apt.patient.user.id,
                    title="Appointment Rescheduled",
                    message=f"Your appointment with {doc_name} has been rescheduled to {new_date} at {new_time}.",
                    event_type="APPOINTMENT_RESCHEDULED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=deduplication_key
                )

            if apt.doctor and apt.doctor.user:
                pat_name = apt.patient.user.username if apt.patient and apt.patient.user else f"Patient #{apt.patient_id}"
                cls.create_notification(
                    user_id=apt.doctor.user.id,
                    title="Appointment Rescheduled",
                    message=f"Appointment #{apt.id} with patient {pat_name} has been moved to {new_date} at {new_time}.",
                    event_type="APPOINTMENT_RESCHEDULED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=deduplication_key
                )
        except Exception as e:
            logger.warning("[NotificationService] notify_appointment_rescheduled error: %s", e)

    @classmethod
    def notify_appointment_cancelled(cls, appointment_id: int, reason: str):
        """Notifies patient and doctor of appointment cancellation."""
        try:
            from apps.core.models import Appointment
            apt = Appointment.objects.select_related("patient__user", "doctor__user").filter(id=appointment_id).first()
            if not apt:
                return

            clean_reason = (reason or "Administrative cancellation").strip()
            event_key = f"APPOINTMENT_CANCELLED:{apt.id}"

            if apt.patient and apt.patient.user:
                cls.create_notification(
                    user_id=apt.patient.user.id,
                    title="Appointment Cancelled",
                    message=f"Your appointment on {apt.appointment_date} has been cancelled. Reason: {clean_reason}",
                    event_type="APPOINTMENT_CANCELLED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=event_key
                )

            if apt.doctor and apt.doctor.user:
                pat_name = apt.patient.user.username if apt.patient and apt.patient.user else f"Patient #{apt.patient_id}"
                cls.create_notification(
                    user_id=apt.doctor.user.id,
                    title="Appointment Cancelled",
                    message=f"Appointment #{apt.id} with patient {pat_name} on {apt.appointment_date} was cancelled. Reason: {clean_reason}",
                    event_type="APPOINTMENT_CANCELLED",
                    resource_type="Appointment",
                    resource_id=str(apt.id),
                    deduplication_key=event_key
                )
        except Exception as e:
            logger.warning("[NotificationService] notify_appointment_cancelled error: %s", e)

    @classmethod
    def notify_consultation_completed(cls, consultation_id: int):
        """
        Notifies patient that consultation is finalized and records are available.
        Strictly protects clinical privacy: DOES NOT include diagnosis, examination, or notes.
        """
        try:
            from apps.core.models import Consultation
            c = Consultation.objects.select_related("patient__user", "doctor__user").filter(id=consultation_id).first()
            if c and c.patient and c.patient.user:
                doc_name = f"Dr. {c.doctor.user.username}" if c.doctor and c.doctor.user else "Your treating physician"
                event_key = f"CONSULTATION_COMPLETED:{c.id}"
                cls.create_notification(
                    user_id=c.patient.user.id,
                    title="Consultation Completed",
                    message=f"{doc_name} has finalized your consultation record. You may view your medical summary online.",
                    event_type="CONSULTATION_COMPLETED",
                    resource_type="Consultation",
                    resource_id=str(c.id),
                    deduplication_key=event_key
                )
        except Exception as e:
            logger.warning("[NotificationService] notify_consultation_completed error: %s", e)

    @classmethod
    def notify_prescription_available(cls, prescription_id: int):
        """
        Notifies patient that an electronic prescription is ready for download.
        Strictly protects clinical privacy: DOES NOT include medication items, dosages, or instructions.
        """
        try:
            from apps.core.models import Prescription
            rx = Prescription.objects.select_related("patient__user", "doctor__user").filter(id=prescription_id).first()
            if rx and rx.patient and rx.patient.user:
                doc_name = f"Dr. {rx.doctor.user.username}" if rx.doctor and rx.doctor.user else "Your prescribing physician"
                event_key = f"PRESCRIPTION_ISSUED:{rx.id}"
                cls.create_notification(
                    user_id=rx.patient.user.id,
                    title="Prescription Issued",
                    message=f"Electronic Prescription #{rx.prescription_number} has been issued by {doc_name}. Digital PDF download is now available in your patient portal.",
                    event_type="PRESCRIPTION_ISSUED",
                    resource_type="Prescription",
                    resource_id=str(rx.id),
                    deduplication_key=event_key
                )
        except Exception as e:
            logger.warning("[NotificationService] notify_prescription_available error: %s", e)
