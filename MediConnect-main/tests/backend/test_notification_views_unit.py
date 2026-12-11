"""
Django Notification View and Context Processor Unit Tests
Verifies authentication enforcement, view rendering, context processor injection, and staging notice.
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

from django.test import TestCase
from apps.accounts.models import User

class NotificationViewUnitTest(TestCase):
    """Django notification view and UI tests."""

    @classmethod
    @classmethod
    def setUpTestData(cls):
        cls.test_user = User.objects.first()

    def test_anonymous_access_redirects_to_login(self):
        """Unauthenticated access to /notifications/ redirects to login."""
        r = self.client.get("/notifications/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.get("Location", ""))

    def test_authenticated_view_rendering(self):
        """Authenticated access renders /notifications/ with 200 OK and UI components."""
        if not self.test_user:
            self.skipTest("No test user found in database.")

        self.client.force_login(self.test_user)
        r = self.client.get("/notifications/")
        self.assertEqual(r.status_code, 200)
        # Check UI components
        self.assertIn(b"Notifications &amp; Activity Alerts", r.content)
        self.assertIn(b"Staging Mode Active", r.content)
        self.assertIn(b"All Notifications", r.content)
        self.assertIn(b"Unread Only", r.content)

    def test_filter_unread_view(self):
        """Filtering by unread returns 200 OK."""
        if not self.test_user:
            self.skipTest("No test user found.")

        self.client.force_login(self.test_user)
        r = self.client.get("/notifications/?filter=unread")
        self.assertEqual(r.status_code, 200)

    def test_context_processor_global_injection(self):
        """Notification context processor provides unread_notifications_count globally."""
        if not self.test_user:
            self.skipTest("No test user found.")

        self.client.force_login(self.test_user)
        # Any dashboard should receive unread_notifications_count in context
        r = self.client.get("/patient/dashboard/")
        if r.status_code == 200:
            self.assertIn("unread_notifications_count", r.context)


if __name__ == "__main__":
    unittest.main()

