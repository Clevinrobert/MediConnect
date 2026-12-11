"""
FastAPI Notification Router Unit Tests
Verifies HTTP endpoints, auth checks, pagination envelope, and read endpoints.
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
DJANGO_DIR = os.path.join(BACKEND_DIR, "django_app")
FASTAPI_DIR = os.path.join(BACKEND_DIR, "fastapi_app")

sys.path.insert(0, FASTAPI_DIR)
sys.path.insert(0, DJANGO_DIR)
sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()

from django.test import TestCase
from fastapi.testclient import TestClient
from main import app
from shared.services.auth_service import AuthService
from apps.accounts.models import User

client = TestClient(app)


class NotificationApiUnitTest(TestCase):
    """FastAPI notification endpoint tests."""

    @classmethod
    def setUpTestData(cls):
        # Pick an existing user to generate a valid test token
        cls.test_user = User.objects.first()
        if cls.test_user:
            cls.token = AuthService.generate_token(
                user_id=cls.test_user.id,
                username=cls.test_user.username,
                roles=cls.test_user.role_names
            )
            cls.headers = {"Authorization": f"Bearer {cls.token}"}
        else:
            cls.headers = {}

    def test_unauthenticated_access_rejected(self):
        """Endpoints reject unauthenticated requests."""
        r = client.get("/api/v1/notifications")
        self.assertIn(r.status_code, [401, 403])

        r = client.get("/api/v1/notifications/unread-count")
        self.assertIn(r.status_code, [401, 403])

    def test_get_notifications_paginated(self):
        """GET /api/v1/notifications returns paginated envelope."""
        r = client.get("/api/v1/notifications", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("items", data)
        self.assertIn("total", data)
        self.assertIn("page", data)
        self.assertIn("page_size", data)
        self.assertIn("total_pages", data)
        self.assertIn("table_ready", data)

    def test_get_unread_count(self):
        """GET /api/v1/notifications/unread-count returns integer count."""
        r = client.get("/api/v1/notifications/unread-count", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("unread_count", data)
        self.assertIsInstance(data["unread_count"], int)

    def test_patch_read_all(self):
        """PATCH /api/v1/notifications/read-all marks unread notifications."""
        r = client.patch("/api/v1/notifications/read-all", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("marked_count", data)

    def test_post_read_all(self):
        """POST /api/v1/notifications/read-all backwards compatibility."""
        r = client.post("/api/v1/notifications/read-all", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["status"], "ok")


if __name__ == "__main__":
    unittest.main()

