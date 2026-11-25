"""
Configuration & Fail-Fast Database Tests for Appointment Service (W2-03).
Validates:
1. Missing APPOINTMENT_DATABASE_URL fails fast with explicit error.
2. No silent port 3306 or shared 'mediconnect' database defaults.
3. Proper selection of APPOINTMENT_DATABASE_URL.
4. Appointment cannot accidentally select Clinical Service URL.
5. Runtime and migration URLs are properly segregated.
"""

import os
import pytest
from unittest.mock import patch


def test_missing_database_url_fails_fast():
    """When no database URL and no SQLite fallback are provided, Settings fails fast."""
    clean_env = {
        "USE_SQLITE_FALLBACK": "False",
        "APPOINTMENT_DATABASE_URL": "",
        "DATABASE_URL": "",
        "DB_HOST": "",
        "DB_PORT": "",
        "DB_NAME": "",
        "DB_USER": "",
        "DB_PASSWORD": "",
        "MYSQL_HOST": "",
        "MYSQL_PORT": "",
        "MYSQL_DATABASE": "",
        "MYSQL_USER": "",
        "MYSQL_PASSWORD": "",
    }
    with patch.dict(os.environ, clean_env, clear=True):
        from src.config import Settings
        s = Settings()
        with pytest.raises(ValueError) as exc_info:
            _ = s.database_url
        assert "APPOINTMENT_DATABASE_URL must be specified" in str(exc_info.value)
        assert "port 3306" in str(exc_info.value).lower()


def test_appointment_selects_canonical_url():
    """Verifies that APPOINTMENT_DATABASE_URL is authoritatively loaded."""
    target_url = "mysql+pymysql://mediconnect_appointment_runtime:TestPass@127.0.0.1:3307/mediconnect_appointment_service_test?charset=utf8mb4"
    with patch.dict(os.environ, {"APPOINTMENT_DATABASE_URL": target_url, "USE_SQLITE_FALLBACK": "False"}, clear=False):
        from src.config import Settings
        s = Settings()
        assert s.database_url == target_url


def test_appointment_cannot_select_clinical_url():
    """Appointment Service must not recognize or use CLINICAL_DATABASE_URL."""
    clinical_url = "mysql+pymysql://mediconnect_clinical_runtime:Pass@127.0.0.1:3307/mediconnect_clinical_service_test?charset=utf8mb4"
    clean_env = {
        "CLINICAL_DATABASE_URL": clinical_url,
        "APPOINTMENT_DATABASE_URL": "",
        "DATABASE_URL": "",
        "USE_SQLITE_FALLBACK": "False",
        "DB_HOST": "",
        "DB_PORT": "",
        "DB_NAME": "",
        "DB_USER": "",
        "DB_PASSWORD": "",
    }
    with patch.dict(os.environ, clean_env, clear=True):
        from src.config import Settings
        s = Settings()
        with pytest.raises(ValueError):
            _ = s.database_url


def test_runtime_and_migrator_credentials_segregation():
    """Verifies that migration URL can be configured independently of runtime URL."""
    runtime_url = "mysql+pymysql://mediconnect_appointment_runtime:RuntimePass@127.0.0.1:3307/mediconnect_appointment_service_test?charset=utf8mb4"
    migrator_url = "mysql+pymysql://mediconnect_appointment_migrator:MigratorPass@127.0.0.1:3307/mediconnect_appointment_service_test?charset=utf8mb4"

    with patch.dict(os.environ, {
        "APPOINTMENT_DATABASE_URL": runtime_url,
        "APPOINTMENT_MIGRATION_DATABASE_URL": migrator_url,
        "USE_SQLITE_FALLBACK": "False"
    }, clear=False):
        from src.config import Settings
        s = Settings()
        assert s.database_url == runtime_url
        assert s.migration_database_url == migrator_url
        assert "runtime" in s.database_url
        assert "migrator" in s.migration_database_url

