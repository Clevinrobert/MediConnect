"""
Database Connection Manager
Provides shared MySQL database connection management and health checks
for both Django and FastAPI components.
"""

import os
import pymysql
from typing import Tuple, Dict, Any, Optional
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv

# Ensure .env is loaded
ENV_PATH = Path(__file__).resolve().parent.parent.parent.parent / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()


def get_db_config() -> Dict[str, Any]:
    """Retrieves validated database connection parameters from environment."""
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "mediconnect"),
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "connect_timeout": 3
    }


def is_sqlite_fallback_enabled() -> bool:
    """Checks if developer explicitly configured local sqlite fallback for offline mode."""
    debug_mode = os.getenv("DJANGO_DEBUG", "True").strip().lower() in ("true", "1", "yes")
    if not debug_mode:
        # Strictly disallowed in production
        return False
    val = os.getenv("USE_SQLITE_FALLBACK", "False").strip().lower()
    return val in ("true", "1", "yes")


@contextmanager
def get_db_connection():
    """
    Context manager yielding an active PyMySQL connection.
    Automatically closes on exit.
    """
    config = get_db_config()
    conn = pymysql.connect(
        host=config["host"],
        port=config["port"],
        user=config["user"],
        password=config["password"],
        database=config["database"],
        charset=config["charset"],
        cursorclass=config["cursorclass"],
        connect_timeout=config["connect_timeout"]
    )
    try:
        yield conn
    finally:
        conn.close()


def check_db_connection() -> Tuple[bool, str, Dict[str, Any]]:
    """
    Validates database connectivity by executing a lightweight ping query.
    Returns (is_connected, message, metadata).
    """
    config = get_db_config()
    meta = {
        "engine": "MySQL",
        "host": config["host"],
        "port": config["port"],
        "database": config["database"],
        "user": config["user"]
    }

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1 AS alive;")
                result = cursor.fetchone()
                if result and result.get("alive") == 1:
                    return True, "Database connection operational.", meta
        return False, "Database query returned unexpected result.", meta
    except Exception as exc:
        err_msg = str(exc)
        # If offline fallback is explicitly enabled in developer's local .env, note it clearly
        if is_sqlite_fallback_enabled():
            meta["engine"] = "SQLite (Local Dev Mode Enabled)"
            return True, f"MySQL not currently reachable ({err_msg}). Local dev fallback active.", meta
        return False, f"MySQL connection failed: {err_msg}", meta

