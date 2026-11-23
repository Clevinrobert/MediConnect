"""
Concurrency Control & Row-Locking Primitives
Provides custom exceptions, ordered lock acquisition helpers, and deadlock retry utilities
with explicit SQLAlchemy session rollback and exponential backoff with jitter.
"""

import time
import random
import functools
import logging
from typing import Callable, Any, Optional

logger = logging.getLogger(__name__)


class AppointmentConflictError(Exception):
    """Raised when an appointment slot is double-booked or conflicts with an existing booking."""
    pass


def is_deadlock_or_timeout(exc: Exception) -> bool:
    """
    Identifies whether an exception represents a transient MySQL deadlock (Error 1213)
    or lock wait timeout (Error 1205).
    Inspects DBAPI underlying error codes and string representations.
    """
    # 1. Inspect underlying DBAPI error from SQLAlchemy OperationalError / DBAPIError
    orig = getattr(exc, "orig", None)
    if orig and hasattr(orig, "args") and len(orig.args) > 0:
        code = orig.args[0]
        if code in (1213, 1205):
            return True

    # 2. Inspect direct args if raised as raw DBAPI / MySQL error
    if hasattr(exc, "args") and len(exc.args) > 0 and isinstance(exc.args[0], int):
        if exc.args[0] in (1213, 1205):
            return True

    # 3. Fallback string representation inspection
    err_str = str(exc).lower()
    return (
        "1213" in err_str
        or "deadlock found" in err_str
        or "1205" in err_str
        or "lock wait timeout" in err_str
    )


def _extract_session(args: tuple, kwargs: dict) -> Optional[Any]:
    """Extracts SQLAlchemy Session from args or kwargs if present."""
    if "db" in kwargs and hasattr(kwargs["db"], "rollback"):
        return kwargs["db"]
    for arg in args:
        if hasattr(arg, "rollback") and hasattr(arg, "commit"):
            return arg
    return None


def retry_on_deadlock(max_retries: int = 3, base_delay: float = 0.05):
    """
    Decorator that retries transactional database operations on MySQL deadlock (Error 1213)
    or lock wait timeout (Error 1205) using exponential backoff with randomized jitter.

    Ensures that before each retry attempt:
    1. The SQLAlchemy Session is explicitly rolled back to reset transaction state.
    2. Identity map cache is refreshed to prevent stale object reads.
    3. Jitter is added to prevent competing workers from synchronized retry collisions.
    4. Non-retryable exceptions (validation, authorization, conflicts) are never retried.
    """
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            attempts = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    if not is_deadlock_or_timeout(exc):
                        # Non-retryable exception: bubble up immediately
                        raise exc

                    attempts += 1

                    # Explicitly rollback and expire dirty session state
                    session = _extract_session(args, kwargs)
                    if session is not None:
                        try:
                            session.rollback()
                            if hasattr(session, "expire_all"):
                                session.expire_all()
                        except Exception as rb_exc:
                            logger.warning(
                                "[Concurrency] Session rollback encountered error during retry cleanup: %s",
                                rb_exc
                            )

                    if attempts <= max_retries:
                        # Exponential backoff with random jitter to avoid thundering herd
                        jitter = random.uniform(0.005, 0.025)
                        delay = base_delay * (2 ** (attempts - 1)) + jitter
                        logger.warning(
                            "[Concurrency] MySQL deadlock/timeout (code 1213/1205) on attempt %d/%d for %s. Retrying in %.3fs...",
                            attempts, max_retries, func.__name__, delay
                        )
                        time.sleep(delay)
                    else:
                        logger.error(
                            "[Concurrency] Deadlock retries exhausted (%d/%d) for %s. Raising original error.",
                            attempts - 1, max_retries, func.__name__
                        )
                        raise exc
        return wrapper
    return decorator

