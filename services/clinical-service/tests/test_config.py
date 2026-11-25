"""
Tests for Clinical Service Configuration Validation & Safe Defaults.
"""

import os
from unittest.mock import patch
from app.core.config import Settings


def test_default_configuration():
    """Verify default configuration attributes and Port 8004 invariant."""
    cfg = Settings()
    assert cfg.SERVICE_NAME == "clinical-service"
    assert cfg.PORT == 8004
    assert cfg.VERSION == "1.0.0"
    assert cfg.API_V1_STR == "/api/v1"
    assert cfg.DB_CONNECT_TIMEOUT == 5
    assert cfg.DB_POOL_PRE_PING is True


def test_dual_database_variable_support():
    """Verify support for both DB_* and MYSQL_* environment variable conventions."""
    with patch.dict(
        os.environ,
        {
            "MYSQL_HOST": "mysql-primary-host",
            "MYSQL_PORT": "3307",
            "MYSQL_DATABASE": "mediconnect_prod",
            "MYSQL_USER": "custom_user",
            "MYSQL_PASSWORD": "custom_password",
            "USE_SQLITE_FALLBACK": "False",
        },
        clear=True,
    ):
        cfg = Settings()
        assert cfg.DB_HOST == "mysql-primary-host"
        assert cfg.DB_PORT == 3307
        assert cfg.DB_NAME == "mediconnect_prod"
        assert cfg.DB_USER == "custom_user"
        assert cfg.DB_PASSWORD == "custom_password"
        assert "mysql-primary-host:3307/mediconnect_prod" in cfg.database_url


def test_safe_database_info_never_leaks_secrets():
    """Verify get_safe_database_info never includes passwords or usernames."""
    cfg = Settings()
    info = cfg.get_safe_database_info()
    assert "password" not in info
    assert "user" not in info
    assert "secret" not in info
    assert "engine" in info


def test_cors_origins_parsing():
    """Verify comma-separated CORS origins string parses into clean list."""
    with patch.dict(os.environ, {"CORS_ORIGINS": " http://localhost:3000 , https://mediconnect.local "}):
        cfg = Settings()
        origins = cfg.cors_origins_list
        assert origins == ["http://localhost:3000", "https://mediconnect.local"]


def test_sqlite_fallback_database_url():
    """Verify SQLite fallback URL construction."""
    with patch.dict(os.environ, {"USE_SQLITE_FALLBACK": "True", "SQLITE_DB_PATH": ":memory:"}):
        cfg = Settings()
        assert cfg.database_url == "sqlite:///:memory:"

