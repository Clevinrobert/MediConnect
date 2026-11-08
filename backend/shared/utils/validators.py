"""
Shared Validators
Reusable validation rules for authentication and user account creation.
"""

import re
from typing import Tuple, Optional

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9_.-]{3,30}$")
PHONE_REGEX = re.compile(r"^\+?[0-9\s\-()]{7,20}$")


def validate_email_format(email: str) -> Tuple[bool, Optional[str]]:
    """Validates basic email structure."""
    if not email or not isinstance(email, str):
        return False, "Email address is required."
    if len(email) > 254:
        return False, "Email address exceeds maximum length of 254 characters."
    if not EMAIL_REGEX.match(email.strip()):
        return False, "Invalid email address format."
    return True, None


def validate_username_format(username: str) -> Tuple[bool, Optional[str]]:
    """Validates that username is 3-30 alphanumeric, dot, dash or underscore chars."""
    if not username or not isinstance(username, str):
        return False, "Username is required."
    cleaned = username.strip()
    if len(cleaned) < 3 or len(cleaned) > 30:
        return False, "Username must be between 3 and 30 characters in length."
    if not USERNAME_REGEX.match(cleaned):
        return False, "Username may only contain letters, numbers, dots, dashes, and underscores."
    return True, None


def validate_password_strength(password: str) -> Tuple[bool, Optional[str]]:
    """
    Enforces password requirements:
    - Minimum 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one number
    """
    if not password or not isinstance(password, str):
        return False, "Password is required."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password must not exceed 128 characters."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter."
    if not re.search(r"[0-9]", password):
        return False, "Password must contain at least one digit."
    return True, None


def validate_phone_format(phone: Optional[str]) -> Tuple[bool, Optional[str]]:
    """Validates optional phone number format."""
    if not phone:
        return True, None
    cleaned = phone.strip()
    if not PHONE_REGEX.match(cleaned):
        return False, "Invalid phone number format."
    return True, None

