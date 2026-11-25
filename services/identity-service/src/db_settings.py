"""
Standalone Django Settings for Identity Service
Provides minimal, isolated configuration for User, Role, and UserRole ORM access.
Does NOT load clinical, appointment, or frontend modules.
"""

import os
from pathlib import Path

try:
    import pymysql
    pymysql.install_as_MySQLdb()
except ImportError:
    pass

# Allow synchronous Django ORM operations in async event loops
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

BASE_DIR = Path(__file__).resolve().parent

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "django-insecure-mediconnect-foundation-key-change-in-production-2026"
)

DEBUG = os.getenv("DEBUG", "False").strip().lower() in ("true", "1", "yes")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "src",
]

AUTH_USER_MODEL = "src.User"

# Cryptographic Password Hasher Policy (Unified 720,000 iterations matching original monolith)
PASSWORD_HASH_ITERATIONS = int(os.getenv("PASSWORD_HASH_ITERATIONS", "720000"))

# Database Configuration
USE_SQLITE_FALLBACK = os.getenv("USE_SQLITE_FALLBACK", "False").strip().lower() in ("true", "1", "yes")

if USE_SQLITE_FALLBACK:
    import tempfile
    test_db = os.getenv("TEST_DB_PATH", os.path.join(tempfile.gettempdir(), "mediconnect_identity_test.sqlite3"))
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": test_db,
        }
    }
else:
    mysql_options = {
        "charset": "utf8mb4",
        "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
    }
    ssl_ca = os.getenv("DB_SSL_CA")
    if ssl_ca and os.path.exists(ssl_ca):
        mysql_options["ssl"] = {"ca": ssl_ca}

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv("DB_NAME", "mediconnect"),
            "USER": os.getenv("DB_USER", "mediconnect_identity_user"),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST", "mysql-service"),
            "PORT": os.getenv("DB_PORT", "3306"),
            "OPTIONS": mysql_options,
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
