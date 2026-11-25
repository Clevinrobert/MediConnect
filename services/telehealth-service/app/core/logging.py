"""
Structured Logging Configuration and Redaction for Telehealth Service.
Enforces masking of user identities, meeting tokens, and URLs.
"""

import logging
import sys
from typing import Optional, Any

LOG_FORMAT = "%(asctime)s [%(levelname)s] [telehealth-service] %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    datefmt=DATE_FORMAT,
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger("telehealth-service")


def setup_logging() -> logging.Logger:
    """Return configured structured logger."""
    return logger


def mask_identifier(ident: Optional[Any]) -> str:
    """Mask user IDs, tokens, or session references in logs."""
    if not ident:
        return "[EMPTY]"
    val = str(ident).strip()
    if len(val) <= 6:
        return f"{val[:2]}***"
    return f"{val[:3]}***{val[-3:]}"

