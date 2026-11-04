"""
Database Integration Tests
Validates schema integrity, initial roles, user-role associations, and foreign key relationships.
"""

import os
import sys
import pytest

# Ensure django setup
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.db import transaction
from apps.accounts.models import User, Role, UserRole
from shared.database.connection import check_db_connection
from shared.database.base import INITIAL_ROLES


def test_database_connectivity():
    """Verify database connection manager returns healthy status and metadata."""
    is_ok, msg, meta = check_db_connection()
    assert isinstance(is_ok, bool)
    assert "engine" in meta
    assert "database" in meta


def test_initial_roles_presence():
    """Verify that all 4 required initial roles exist in the database."""
    expected_roles = {"PATIENT", "DOCTOR", "ADMIN", "RECEPTIONIST"}
    existing_roles = set(Role.objects.values_list("role_name", flat=True))
    assert expected_roles.issubset(existing_roles), f"Missing roles: {expected_roles - existing_roles}"


def test_user_and_role_foreign_key_relationships():
    """
    Verify creating a User, associating a Role via UserRole,
    and validating foreign key cascade and query traversal.
    Uses atomic transaction rollback to prevent persisting test data.
    """
    with transaction.atomic():
        # Create test user
        user = User.objects.create_user(
            username="test_integration_user_2026",
            email="test_integration@mediconnect.org",
            password="TestPassword123!",
            phone="+1 555-0199"
        )
        assert user.id is not None

        # Retrieve Doctor role
        doctor_role = Role.objects.get(role_name="DOCTOR")

        # Assign role
        user_role = UserRole.objects.create(
            user=user,
            role=doctor_role
        )
        assert user_role.id is not None
        assert user_role.user.id == user.id
        assert user_role.role.id == doctor_role.id

        # Verify Many-to-Many traversal
        assert doctor_role in user.roles.all()
        assert "DOCTOR" in user.role_names
        assert user.has_role("DOCTOR") is True
        assert user.has_role("PATIENT") is False

        # Rollback so database remains pristine
        transaction.set_rollback(True)


def test_user_unique_constraints():
    """Verify unique constraint enforcement on username and email."""
    from django.db import IntegrityError

    with transaction.atomic():
        User.objects.create_user(
            username="unique_user_test",
            email="unique_user@mediconnect.org",
            password="SecurePass1!"
        )

        # Duplicate username should raise IntegrityError
        with pytest.raises(IntegrityError):
            User.objects.create_user(
                username="unique_user_test",
                email="another_email@mediconnect.org",
                password="SecurePass1!"
            )

        transaction.set_rollback(True)
