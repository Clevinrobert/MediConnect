"""
Database Connection & SQLAlchemy 2.0 Engine Initialization.
Provides session management, connection pooling, and safe health probes for Clinical Service.

IMPORTANT SAFETY INVARIANTS:
- No automatic table creation (Base.metadata.create_all is strictly prohibited).
- No migrations executed at runtime.
- No schema alterations or destructive operations.
"""

import os
from typing import Generator, Tuple, Dict, Any
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.core.config import settings
from app.core.logging import logger

# Build connection parameters
connect_args: Dict[str, Any] = {}

if settings.USE_SQLITE_FALLBACK:
    connect_args["check_same_thread"] = False
    engine = create_engine(
        settings.database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        echo=settings.DEBUG,
    )
else:
    connect_args["connect_timeout"] = settings.DB_CONNECT_TIMEOUT
    if settings.DB_SSL_CA and os.path.exists(settings.DB_SSL_CA):
        connect_args["ssl"] = {"ca": settings.DB_SSL_CA}

    engine = create_engine(
        settings.database_url,
        connect_args=connect_args,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=settings.DB_POOL_PRE_PING,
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
    Actively probes database connectivity for readiness checks without exposing credentials.
    Returns: (is_connected, message, safe_metadata)
    """
    safe_info = settings.get_safe_database_info()

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        return True, "Database connection active and responsive", safe_info
    except Exception as exc:
        # Sanitize error message to ensure no connection URLs or passwords leak
        err_msg = str(exc)
        if settings.DB_PASSWORD in err_msg:
            err_msg = err_msg.replace(settings.DB_PASSWORD, "********")
        logger.warning(f"Database readiness probe failed: {err_msg}")
        return False, f"Database connectivity check failed: {err_msg}", safe_info

