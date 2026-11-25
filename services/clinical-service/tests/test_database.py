"""
Tests for Database Connection Lifecycle, Failure Handling, and Safety Invariants.
"""

from unittest.mock import patch, MagicMock
from sqlalchemy.orm import Session
from app.db.session import check_db_connection, get_db, Base, engine


def test_check_db_connection_success():
    """Verify check_db_connection returns True and valid safe info on active connection."""
    is_connected, message, metadata = check_db_connection()
    assert is_connected is True
    assert "active" in message.lower()
    assert metadata["engine"] == "SQLite"
    assert "password" not in metadata


def test_check_db_connection_exception_sanitizes_password():
    """Verify check_db_connection catches exceptions and sanitizes sensitive credentials."""
    with patch.object(engine, "connect", side_effect=Exception("Access denied for user using password: SecretPassword123!")):
        with patch("app.db.session.settings.DB_PASSWORD", "SecretPassword123!"):
            is_connected, message, metadata = check_db_connection()
            assert is_connected is False
            assert "SecretPassword123!" not in message
            assert "********" in message


def test_get_db_session_lifecycle():
    """Verify get_db generator yields a valid session and closes it cleanly."""
    gen = get_db()
    db = next(gen)
    assert isinstance(db, Session)
    try:
        pass
    finally:
        try:
            next(gen)
        except StopIteration:
            pass


def test_no_database_schema_creation_at_startup():
    """
    STRICT INVARIANT:
    Verify that Clinical Service does NOT define or execute automatic Base.metadata.create_all()
    on startup. The metadata must also NOT register unapproved tables like clinical_outbox_events.
    """
    with patch.object(Base.metadata, "create_all") as mock_create_all:
        from app.main import app
        # Verify create_all is never invoked
        mock_create_all.assert_not_called()

    # Verify outbox table is NOT yet registered in Phase 6B.2
    table_names = list(Base.metadata.tables.keys())
    assert "clinical_outbox_events" not in table_names

