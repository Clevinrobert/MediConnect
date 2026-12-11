"""Shared setup for Django backend tests running against an isolated test DB."""

import pytest


def pytest_collection_modifyitems(items):
    """Backend tests use Django models through both Django and FastAPI clients."""
    for item in items:
        item.add_marker(pytest.mark.django_db)


@pytest.fixture(scope="session", autouse=True)
def seed_backend_test_database(django_db_setup, django_db_blocker):
    """Create the stable demo records expected by the backend test suite."""
    from django.core.management import call_command

    with django_db_blocker.unblock():
        call_command("seed_roles", verbosity=0)
        call_command("seed_phase2_data", verbosity=0)
        call_command("seed_phase3_data", verbosity=0)


@pytest.fixture(autouse=True)
def reseed_after_transactional_flush(request, django_db_blocker):
    """Restore demo rows when a prior transactional test flushed the DB."""
    marker = request.node.get_closest_marker("django_db")
    transactional = bool(marker and marker.kwargs.get("transaction", False))
    request.getfixturevalue("transactional_db" if transactional else "db")

    from django.core.management import call_command
    from apps.accounts.models import User

    with django_db_blocker.unblock():
        # A test flush can leave role rows behind while deleting demo users.
        # Check the users the API/profile/scheduling suites actually need.
        expected_users = {"admin", "dr_smith", "patient_john", "receptionist_mary"}
        seeded_users = set(
            User.objects.filter(username__in=expected_users).values_list("username", flat=True)
        )
        # For ordinary tests, any repair seed is part of that test transaction
        # and rolls back; for transaction tests it persists after a flush.
        if seeded_users == expected_users:
            return
        call_command("seed_roles", verbosity=0)
        call_command("seed_phase2_data", verbosity=0)
        call_command("seed_phase3_data", verbosity=0)
