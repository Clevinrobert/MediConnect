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
