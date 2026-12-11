"""
Pytest configuration for MediConnect test suite.
Enforces strict test database isolation to prevent test pollution of the development database.
"""
import os
import sys
from pathlib import Path
import pytest

# Ensure project directories are in sys.path
TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
DJANGO_DIR = BACKEND_DIR / "django_app"

for p in [str(PROJECT_ROOT), str(BACKEND_DIR), str(DJANGO_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Set test environment overrides before Django is imported/setup
# Target database MUST be 'test_mediconnect'
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
test_db_name = os.getenv("TEST_DB_NAME", "test_mediconnect")
os.environ["DB_NAME"] = test_db_name

if os.getenv("TEST_DB_USER"):
    os.environ["DB_USER"] = os.getenv("TEST_DB_USER")
if os.getenv("TEST_DB_PASSWORD"):
    os.environ["DB_PASSWORD"] = os.getenv("TEST_DB_PASSWORD")


def pytest_configure(config):
    """
    Early test suite configuration hook.
    Validates that the database connection points strictly to 'test_mediconnect'
    and terminates test execution immediately if attempting to run against 'mediconnect'.
    """
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()

    from django.conf import settings
    configured_db_name = settings.DATABASES["default"]["NAME"]

    # 1. Reject live development database
    if configured_db_name == "mediconnect":
        raise pytest.UsageError(
            "\n"
            "====================================================================================\n"
            "CRITICAL SAFETY VIOLATION: Live Development Database Target Detected!\n"
            "Pytest is configured to connect to 'mediconnect'.\n"
            "Running tests against the development database is strictly prohibited to prevent\n"
            "data pollution and fixture leakage.\n"
            "Configure a dedicated test database 'test_mediconnect'.\n"
            "====================================================================================\n"
        )

    # pytest-django blocks database access during pytest configuration. Validate
    # the configured test DB here and verify the live connection in a fixture.
    if not os.getenv("USE_SQLITE_FALLBACK", "False").lower() in ("true", "1", "yes"):
        return

    raise pytest.UsageError(
        "The portal test suite requires its dedicated MySQL test database. "
        "Do not run it against the SQLite development fallback."
    )


@pytest.fixture(scope="session", autouse=True)
def verify_dedicated_test_database(django_db_blocker):
    """Verify the live connection after pytest-django has initialized its blocker."""
    from django.conf import settings
    from django.db import connection

    configured_db_name = settings.DATABASES["default"]["NAME"]
    try:
        with django_db_blocker.unblock():
            connection.ensure_connection()
            with connection.cursor() as cursor:
                cursor.execute("SELECT DATABASE(), CURRENT_USER();")
                active_db, current_user = cursor.fetchone()

        if active_db == "mediconnect" or not str(active_db).startswith("test_"):
            raise pytest.UsageError(
                "\n"
                "====================================================================================\n"
                "CRITICAL SAFETY VIOLATION: MySQL connection is not using a test database!\n"
                "Halting test suite immediately.\n"
                "====================================================================================\n"
            )

        print(f"\n[Test Isolation] Verified dedicated test database: {active_db} as user: {current_user}")

    except Exception as exc:
        if isinstance(exc, pytest.UsageError):
            raise
        raise pytest.UsageError(
            f"\n"
            f"====================================================================================\n"
            f"CRITICAL ERROR: Failed to connect to dedicated test database '{configured_db_name}':\n"
            f"{exc}\n"
            f"Tests cannot run until 'test_mediconnect' is provisioned and accessible.\n"
            f"====================================================================================\n"
        )

