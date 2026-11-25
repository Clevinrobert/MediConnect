"""
SQLAlchemy 2.0 Database Session and Engine for Telehealth Service.
Zero DDL migrations executed against production/shared MySQL at startup.
"""

from typing import Generator, Tuple, Dict, Any
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.core.config import settings
from app.core.logging import logger

Base = declarative_base()

# Safe engine configuration
connect_args = {"check_same_thread": False} if settings.USE_SQLITE_FALLBACK else {
    "connect_timeout": settings.DB_CONNECT_TIMEOUT,
}

if settings.USE_SQLITE_FALLBACK:
    from sqlalchemy.pool import StaticPool
    engine = create_engine(
        settings.database_url,
        connect_args=connect_args,
        poolclass=StaticPool,
        echo=settings.DEBUG,
    )
else:
    engine = create_engine(
        settings.database_url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=settings.DB_POOL_PRE_PING,
        connect_args=connect_args,
        echo=settings.DEBUG,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding isolated database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> Tuple[bool, str, Dict[str, Any]]:
    """Safe health probe checking DB connectivity with SELECT 1."""
    safe_info = settings.get_safe_database_info()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "Database connection verified successfully", safe_info
    except Exception as exc:
        logger.error(f"Database readiness probe failed: {type(exc).__name__}")
        return False, str(exc), safe_info

