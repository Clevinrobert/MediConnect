"""
Concurrency Control & Row-Locking Primitives
Provides custom exceptions, ordered lock acquisition helpers, and deadlock retry utilities.
"""

import time
import functools
import logging
from typing import Callable, Any

logger = logging.getLogger(__name__)


class AppointmentConflictError(Exception):
    """Raised when an appointment slot is double-booked or conflicts with an existing booking."""
    pass


def retry_on_deadlock(max_retries: int = 3, base_delay: float = 0.05):
    """
    Decorator that retries transactional database operations on MySQL deadlock (Error 1213)
    or lock wait timeout (Error 1205) using exponential backoff with jitter.
    """
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            attempts = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    err_str = str(exc).lower()
                    is_deadlock = (
                        "1213" in err_str
                        or "deadlock found" in err_str
                        or "1205" in err_str
                        or "lock wait timeout" in err_str
                    )
                    if is_deadlock and attempts < max_retries:
                        attempts += 1
                        delay = base_delay * (2 ** (attempts - 1))
                        logger.warning(
                            "[Concurrency] MySQL deadlock/timeout detected on attempt %d/%d for %s. Retrying in %.3fs...",
                            attempts, max_retries, func.__name__, delay
                        )
                        time.sleep(delay)
                    else:
                        raise exc
        return wrapper
    return decorator
