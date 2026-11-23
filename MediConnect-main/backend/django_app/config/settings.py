"""
Django settings for MediConnect Hospital Appointment & Telehealth System.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# BASE_DIR: backend/django_app
BASE_DIR = Path(__file__).resolve().parent.parent
# BACKEND_DIR: backend
BACKEND_DIR = BASE_DIR.parent
# PROJECT_ROOT: mediCONNECTsystem (workspace root)
PROJECT_ROOT = BACKEND_DIR.parent

# Ensure backend and workspace directories are on sys.path
for p in [str(BASE_DIR), str(BACKEND_DIR), str(PROJECT_ROOT)]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Load environment configuration
ENV_FILE = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(ENV_FILE)
else:
    load_dotenv()

# Security & Core Settings
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "mediconnect-foundation-insecure-secret-key-2026")
DEBUG = os.getenv("DJANGO_DEBUG", "True").strip().lower() in ("true", "1", "yes")

raw_allowed_hosts = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
ALLOWED_HOSTS = [h.strip() for h in raw_allowed_hosts.split(",") if h.strip()]
if "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # MediConnect Internal Apps
    "apps.accounts.apps.AccountsConfig",
    "apps.core.apps.CoreConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# Frontend Directories
FRONTEND_DIR = PROJECT_ROOT / "frontend"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            FRONTEND_DIR / "templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.notification_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database Configuration
# Primary: MySQL (Django ORM as the Authoritative Schema Owner)
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "mediconnect")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
USE_SQLITE_FALLBACK = os.getenv("USE_SQLITE_FALLBACK", "False").strip().lower() in ("true", "1", "yes")

# Determine active database configuration
if USE_SQLITE_FALLBACK:
    if not DEBUG:
        raise RuntimeError(
            "CRITICAL PRODUCTION ERROR: SQLite fallback is strictly prohibited when DJANGO_DEBUG=False. "
            "MediConnect requires a live MySQL 8 (InnoDB) instance in production environments."
        )
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": PROJECT_ROOT / "database" / "mediconnect_dev.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": DB_NAME,
            "USER": DB_USER,
            "PASSWORD": DB_PASSWORD,
            "HOST": DB_HOST,
            "PORT": DB_PORT,
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET default_storage_engine=INNODB;",
            },
        }
    }

# Custom User Model
AUTH_USER_MODEL = "accounts.User"

# Password Validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATICFILES_DIRS = [
    FRONTEND_DIR / "static",
]
STATIC_ROOT = PROJECT_ROOT / "staticfiles"

# Media storage
MEDIA_URL = "/storage/"
MEDIA_ROOT = PROJECT_ROOT / "storage"

# Protected Document Storage (Outside Public Media / Static Directories)
MEDICONNECT_DOCUMENT_ROOT = Path(
    os.environ.get("MEDICONNECT_DOCUMENT_ROOT", str(PROJECT_ROOT / "protected_documents" / "prescriptions"))
)

# Hospital / Healthcare Facility Identity Configuration
HOSPITAL_NAME = os.environ.get("MEDICONNECT_HOSPITAL_NAME", "MediConnect General Hospital")
HOSPITAL_ADDRESS = os.environ.get("MEDICONNECT_HOSPITAL_ADDRESS", "100 Healthcare Boulevard, Suite 400, Metro City, MC 90210")
HOSPITAL_PHONE = os.environ.get("MEDICONNECT_HOSPITAL_PHONE", "+1 (800) 555-MEDI")
HOSPITAL_EMAIL = os.environ.get("MEDICONNECT_HOSPITAL_EMAIL", "prescriptions@mediconnect.health")

# Default primary key field type
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Authentication redirection
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"

# Security headers & session protection
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # Allows standard client-side CSRF token access if needed
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_AGE = 86400  # 1 day
