"""
Unit Tests for NotificationService and Event Integration
Uses pure unittest.mock to test service logic in complete database isolation.
Guarantees NO database mutations or live queries are executed.
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
DJANGO_DIR = os.path.join(BACKEND_DIR, "django_app")
sys.path.insert(0, DJANGO_DIR)
sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()

import unittest
from unittest.mock import MagicMock, patch, call
from datetime import datetime, date, time
from django.db import OperationalError, ProgrammingError, IntegrityError
from django.utils import timezone

from shared.services.notification_service import NotificationService


class NotificationServiceUnitTest(unittest.TestCase):
    """Isolated unit tests for NotificationService methods."""

    def test_resolve_action_url(self):
        """Action URL mapping returns correct route for each resource type."""
        self.assertEqual(NotificationService.resolve_action_url("Appointment", "12"), "/patient/appointments/")
        self.assertEqual(NotificationService.resolve_action_url("Consultation", "5"), "/patient/history/")
        self.assertEqual(NotificationService.resolve_action_url("Prescription", "99"), "/patient/prescriptions/")
        self.assertEqual(NotificationService.resolve_action_url("Unknown", "1"), "/notifications/")

    @patch("apps.core.models.Notification.objects.filter")
    @patch("apps.core.models.Notification.objects.create")
    def test_create_notification_success(self, mock_create, mock_filter):
        """Notification creation persists record when no duplicate exists."""
        mock_filter.return_value.values_list.return_value.first.return_value = None
        mock_instance = MagicMock()
        mock_instance.id = 101
        mock_create.return_value = mock_instance

        notif_id = NotificationService.create_notification(
            user_id=1,
            title="Appointment Scheduled",
            message="Your appointment is set.",
            event_type="APPOINTMENT_BOOKED",
            resource_type="Appointment",
            resource_id="50",
            deduplication_key="APPOINTMENT_BOOKED:50"
        )
        self.assertEqual(notif_id, 101)
        mock_create.assert_called_once()

    @patch("apps.core.models.Notification.objects.filter")
    @patch("apps.core.models.Notification.objects.create")
    def test_repeated_request_with_same_deduplication_key(self, mock_create, mock_filter):
        """Repeated request with existing key returns existing ID without invoking create()."""
        mock_filter.return_value.values_list.return_value.first.return_value = 42

        notif_id = NotificationService.create_notification(
            user_id=1,
            title="Appointment Scheduled",
            message="Your appointment is set.",
            event_type="APPOINTMENT_BOOKED",
            resource_type="Appointment",
            resource_id="50",
            deduplication_key="APPOINTMENT_BOOKED:50"
        )
        self.assertEqual(notif_id, 42)
        mock_create.assert_not_called()

    @patch("apps.core.models.Notification.objects.filter")
    @patch("apps.core.models.Notification.objects.create")
    def test_concurrent_uniqueness_conflict_and_recovery(self, mock_create, mock_filter):
        """
        Simulates concurrent race condition:
        Initial lookup misses (None), concurrent thread inserts first, create() raises
        IntegrityError (MySQL 1062). Service catches IntegrityError outside savepoint,
        retrieves and returns the existing record ID without crashing.
        """
        # Initial check returns None; recovery check returns 505
        mock_filter.return_value.values_list.return_value.first.side_effect = [None, 505]
        mock_create.side_effect = IntegrityError("(1062, Duplicate entry '1-APPT:10' for key 'unique_user_deduplication_key')")

        notif_id = NotificationService.create_notification(
            user_id=1,
            title="Appointment Scheduled",
            message="Your appointment is set.",
            event_type="APPOINTMENT_BOOKED",
            resource_type="Appointment",
            resource_id="10",
            deduplication_key="APPT:10"
        )
        self.assertEqual(notif_id, 505)

    @patch("apps.core.models.Notification.objects.filter")
    @patch("apps.core.models.Notification.objects.create")
    def test_multiple_null_keys_allowed(self, mock_create, mock_filter):
        """General announcements with deduplication_key=None are always inserted without collision."""
        mock_first = MagicMock(id=201)
        mock_second = MagicMock(id=202)
        mock_create.side_effect = [mock_first, mock_second]

        id1 = NotificationService.create_notification(
            user_id=1,
            title="General Notice 1",
            message="Broadcast 1",
            event_type="ANNOUNCEMENT",
            deduplication_key=None
        )
        id2 = NotificationService.create_notification(
            user_id=1,
            title="General Notice 2",
            message="Broadcast 2",
            event_type="ANNOUNCEMENT",
            deduplication_key=None
        )
        self.assertEqual(id1, 201)
        self.assertEqual(id2, 202)
        # Fast lookup filter must NOT be called when key is None
        mock_filter.assert_not_called()
        self.assertEqual(mock_create.call_count, 2)

    @patch("apps.core.models.Notification.objects.create")
    def test_missing_table_defensive_handling(self, mock_create):
        """Missing table error (1146) logs warning and returns None without raising."""
        mock_create.side_effect = OperationalError("1146: Table 'mediconnect.notifications' doesn't exist")
        notif_id = NotificationService.create_notification(
            user_id=1,
            title="Test",
            message="Message",
            event_type="TEST"
        )
        self.assertIsNone(notif_id)

    @patch("apps.core.models.Notification.objects.create")
    def test_unexpected_database_error_handling(self, mock_create):
        """Unexpected database error is caught, logged with traceback, and returns None."""
        mock_create.side_effect = Exception("Fatal connection reset by peer")
        notif_id = NotificationService.create_notification(
            user_id=1,
            title="Test",
            message="Message",
            event_type="TEST"
        )
        self.assertIsNone(notif_id)

    @patch("apps.core.models.Notification.objects.filter")
    def test_list_notifications_defensive_on_missing_table(self, mock_filter):
        """Missing table returns structured empty response with table_ready=False."""
        mock_filter.side_effect = OperationalError("1146: Table 'mediconnect.notifications' doesn't exist")
        res = NotificationService.list_notifications(user_id=1)
        self.assertEqual(res["items"], [])
        self.assertEqual(res["total"], 0)
        self.assertFalse(res["table_ready"])

    @patch("apps.core.models.Notification.objects.filter")
    def test_get_unread_count_defensive_on_missing_table(self, mock_filter):
        """Missing table returns unread count of 0 without error."""
        mock_filter.side_effect = OperationalError("1146: Table 'mediconnect.notifications' doesn't exist")
        count = NotificationService.get_unread_count(user_id=1)
        self.assertEqual(count, 0)

    @patch("apps.core.models.Notification.objects.filter")
    def test_mark_as_read_ownership_and_success(self, mock_filter):
        """Mark as read updates only matching id and user_id."""
        mock_qs = MagicMock()
        mock_qs.update.return_value = 1
        mock_filter.return_value = mock_qs

        success = NotificationService.mark_as_read(notification_id=10, user_id=5)
        self.assertTrue(success)
        mock_filter.assert_called_with(id=10, user_id=5)

    @patch("apps.core.models.Notification.objects.filter")
    def test_mark_all_as_read(self, mock_filter):
        """Mark all as read updates all unread notifications for caller."""
        mock_qs = MagicMock()
        mock_qs.update.return_value = 4
        mock_filter.return_value = mock_qs

        count = NotificationService.mark_all_as_read(user_id=5)
        self.assertEqual(count, 4)
        mock_filter.assert_called_with(user_id=5, is_read=False)


class NotificationReschedulingUnitTest(unittest.TestCase):
    """Tests verifying the clinical audit-linked rescheduling idempotency key behavior."""

    @patch.object(NotificationService, "create_notification")
    @patch("apps.core.models.Appointment.objects.select_related")
    def test_two_different_reschedules_create_separate_notifications(self, mock_select, mock_create):
        """Subsequent reschedules with different audit IDs produce separate notifications."""
        mock_apt = MagicMock()
        mock_apt.id = 99
        mock_apt.patient.user.id = 10
        mock_apt.doctor.user.id = 20
        mock_apt.doctor.user.username = "dr_jones"
        mock_apt.patient.user.username = "alice"
        mock_select.return_value.filter.return_value.first.return_value = mock_apt

        # First reschedule with audit ID 1001
        NotificationService.notify_appointment_rescheduled(
            appointment_id=99,
            new_date="2026-11-15",
            new_time="10:00",
            deduplication_key="APPOINTMENT_RESCHEDULE:99:audit:1001"
        )
        self.assertEqual(mock_create.call_count, 2)
        patient_call = mock_create.call_args_list[0][1]
        self.assertEqual(patient_call["deduplication_key"], "APPOINTMENT_RESCHEDULE:99:audit:1001")

        # Second reschedule with audit ID 1002
        NotificationService.notify_appointment_rescheduled(
            appointment_id=99,
            new_date="2026-11-20",
            new_time="14:00",
            deduplication_key="APPOINTMENT_RESCHEDULE:99:audit:1002"
        )
        self.assertEqual(mock_create.call_count, 4)
        patient_second_call = mock_create.call_args_list[2][1]
        self.assertEqual(patient_second_call["deduplication_key"], "APPOINTMENT_RESCHEDULE:99:audit:1002")

    @patch.object(NotificationService, "create_notification")
    @patch("apps.core.models.Appointment.objects.select_related")
    def test_duplicate_delivery_of_same_rescheduling_event(self, mock_select, mock_create):
        """Retrying the exact same rescheduling event reuses the same audit key."""
        mock_apt = MagicMock()
        mock_apt.id = 99
        mock_apt.patient.user.id = 10
        mock_apt.doctor.user.id = 20
        mock_select.return_value.filter.return_value.first.return_value = mock_apt

        # Dispatch twice with the same key
        key = "APPOINTMENT_RESCHEDULE:99:audit:1001"
        NotificationService.notify_appointment_rescheduled(99, "2026-11-15", "10:00", deduplication_key=key)
        NotificationService.notify_appointment_rescheduled(99, "2026-11-15", "10:00", deduplication_key=key)

        for c in mock_create.call_args_list:
            self.assertEqual(c[1]["deduplication_key"], key)


class NotificationPrivacyUnitTest(unittest.TestCase):
    """Tests ensuring patient medical privacy is preserved in notification payloads."""

    @patch.object(NotificationService, "create_notification")
    @patch("apps.core.models.Consultation.objects.select_related")
    def test_consultation_completed_privacy(self, mock_select, mock_create_notif):
        """Consultation completion notification contains NO diagnosis or notes."""
        mock_c = MagicMock()
        mock_c.id = 7
        mock_c.patient.user.id = 20
        mock_c.doctor.user.username = "dr_watson"
        mock_select.return_value.filter.return_value.first.return_value = mock_c

        NotificationService.notify_consultation_completed(consultation_id=7)

        mock_create_notif.assert_called_once()
        kwargs = mock_create_notif.call_args[1]
        self.assertEqual(kwargs["user_id"], 20)
        self.assertEqual(kwargs["deduplication_key"], "CONSULTATION_COMPLETED:7")
        self.assertNotIn("diagnosis", kwargs["message"].lower())
        self.assertNotIn("treatment", kwargs["message"].lower())
        self.assertIn("medical summary online", kwargs["message"])

    @patch.object(NotificationService, "create_notification")
    @patch("apps.core.models.Prescription.objects.select_related")
    def test_prescription_issued_privacy(self, mock_select, mock_create_notif):
        """Prescription issuance notification contains NO drug items, dosages, or quantities."""
        mock_rx = MagicMock()
        mock_rx.id = 88
        mock_rx.prescription_number = "RX-2026-999"
        mock_rx.patient.user.id = 30
        mock_rx.doctor.user.username = "dr_watson"
        mock_select.return_value.filter.return_value.first.return_value = mock_rx

        NotificationService.notify_prescription_available(prescription_id=88)

        mock_create_notif.assert_called_once()
        kwargs = mock_create_notif.call_args[1]
        self.assertEqual(kwargs["user_id"], 30)
        self.assertEqual(kwargs["deduplication_key"], "PRESCRIPTION_ISSUED:88")
        self.assertIn("RX-2026-999", kwargs["message"])
        self.assertNotIn("mg", kwargs["message"].lower())
        self.assertNotIn("tablet", kwargs["message"].lower())


if __name__ == "__main__":
    unittest.main()
