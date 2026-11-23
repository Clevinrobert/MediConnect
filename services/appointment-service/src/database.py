"""
Database Connection & SQLAlchemy 2.0 Engine Initialization
Provides session management, connection pooling, and health probes for Appointment Service.
"""

import os
from typing import Generator, Tuple, Dict, Any
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from .config import settings

# Construct SQLAlchemy engine
connect_args = {}
if settings.USE_SQLITE_FALLBACK:
    connect_args["check_same_thread"] = False
else:
    if settings.DB_SSL_CA and os.path.exists(settings.DB_SSL_CA):
        connect_args["ssl"] = {"ca": settings.DB_SSL_CA}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    echo=settings.DEBUG,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Dependency providing a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> Tuple[bool, str, Dict[str, Any]]:
    """
    Actively probes database connectivity for readiness checks.
    Returns: (is_connected, message, metadata)
    """
    if settings.USE_SQLITE_FALLBACK:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1;"))
            return True, "SQLite database connection active (isolated test mode)", {
                "engine": "SQLite",
                "host": "localhost",
                "port": 0,
                "database": settings.SQLITE_DB_PATH or ":memory:",
            }
        except Exception as exc:
            return False, f"SQLite connection failed: {str(exc)}", {"engine": "SQLite"}

    # Probe MySQL
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        return True, "MySQL database connection active and healthy", {
            "engine": "MySQL",
            "host": settings.DB_HOST,
            "port": settings.DB_PORT,
            "database": settings.DB_NAME,
        }
    except Exception as exc:
        return False, f"MySQL connection failed: {str(exc)}", {
            "engine": "MySQL",
            "host": settings.DB_HOST,
            "port": settings.DB_PORT,
            "database": settings.DB_NAME,
        }

