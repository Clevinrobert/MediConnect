"""
Database Connection & ORM Bootstrap for Identity Service
Initializes standalone Django ORM and provides PyMySQL connectivity health checks.
"""

import os
import sys
from pathlib import Path
from typing import Tuple, Dict, Any

# Allow synchronous Django ORM calls across threads/event loops
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

# Ensure src is on sys.path
SRC_DIR = Path(__file__).resolve().parent
SERVICE_DIR = SRC_DIR.parent
for p in [str(SRC_DIR), str(SERVICE_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)


def init_django():
    """Bootstraps isolated Django runtime for Identity Service models."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "src.db_settings")
    import django
    try:
        django.setup()
    except RuntimeError:
        # Already initialized
        pass


def check_db_connection() -> Tuple[bool, str, Dict[str, Any]]:
    """
    Actively tests database connectivity.
    Works for both MySQL and SQLite fallback.
    Returns: (is_connected, message, metadata_dict)
    """
    use_sqlite = os.getenv("USE_SQLITE_FALLBACK", "False").strip().lower() in ("true", "1", "yes")

    if use_sqlite:
        try:
            from django.db import connection
            connection.ensure_connection()
            return True, "SQLite database connection active (in-memory mode)", {
                "engine": "SQLite",
                "host": "localhost",
                "port": 0,
                "database": ":memory:"
            }
        except Exception as e:
            return False, f"SQLite connection failed: {str(e)}", {"engine": "SQLite"}

    # PyMySQL validation for MySQL
    try:
        import pymysql
        host = os.getenv("DB_HOST", "127.0.0.1")
        port = int(os.getenv("DB_PORT", "3306"))
        user = os.getenv("DB_USER", "root")
        password = os.getenv("DB_PASSWORD", "")
        database = os.getenv("DB_NAME", "mediconnect")

        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset="utf8mb4",
            connect_timeout=3
        )
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1;")
            cursor.fetchone()
        conn.close()

        return True, "MySQL database connection active and healthy", {
            "engine": "MySQL",
            "host": host,
            "port": port,
            "database": database
        }
    except Exception as exc:
        return False, f"MySQL connection failed: {str(exc)}", {
            "engine": "MySQL",
            "host": os.getenv("DB_HOST", "127.0.0.1"),
            "port": int(os.getenv("DB_PORT", "3306")),
            "database": os.getenv("DB_NAME", "mediconnect")
        }
