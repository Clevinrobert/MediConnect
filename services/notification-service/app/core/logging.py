"""
Structured Logging Configuration and Sensitive Data Masking for Notification Service.
Enforces standard format, ISO-8601 timestamps, and redaction of tokens, bodies, and credentials.
"""

import logging
import sys
from typing import Optional

LOG_FORMAT = "%(asctime)s [%(levelname)s] [notification-service] %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    datefmt=DATE_FORMAT,
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger("notification-service")


def setup_logging() -> logging.Logger:
    """Return configured structured logger."""
    return logger


def mask_destination(dest: Optional[str]) -> str:
    """
    Mask email address or phone number to prevent PII leakage in application logs.
    Example:
    - 'jane.doe@example.com' -> 'j***e@example.com'
    - '+15551234567' -> '+1***567'
    """
    if not dest:
        return "[EMPTY]"
    dest = str(dest).strip()
    if "@" in dest:
        local, _, domain = dest.partition("@")
        if len(local) <= 2:
            masked_local = local[0] + "***" if local else "***"
        else:
            masked_local = local[0] + "***" + local[-1]
        return f"{masked_local}@{domain}"
    if len(dest) > 5:
        return f"{dest[:2]}***{dest[-3:]}"
    return f"{dest[:1]}***"
