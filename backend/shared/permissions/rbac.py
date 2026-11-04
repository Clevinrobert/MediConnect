"""
Role-Based Access Control (RBAC) Module
Defines authoritative system roles and common permission checks shared by
both the Django web portal and the FastAPI REST API layer.
"""

from enum import Enum
from typing import Iterable, Union


class RoleEnum(str, Enum):
    """Authoritative role definitions for MediConnect."""
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"
    RECEPTIONIST = "RECEPTIONIST"

    @classmethod
    def all_roles(cls) -> list[str]:
        return [role.value for role in cls]


def normalize_roles(roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> set[str]:
    """Converts a role or list of roles into an uppercase string set."""
    if isinstance(roles, str):
        return {roles.upper()}
    normalized = set()
    for r in roles:
        if isinstance(r, RoleEnum):
            normalized.add(r.value.upper())
        elif isinstance(r, str):
            normalized.add(r.upper())
    return normalized


def has_role(user_roles: Union[str, Iterable[Union[str, RoleEnum]]],
             allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> bool:
    """
    Checks if the user has any of the allowed roles.
    Admins automatically satisfy all role checks.
    """
    u_roles = normalize_roles(user_roles)
    # Admin has universal role access
    if RoleEnum.ADMIN.value in u_roles:
        return True

    a_roles = normalize_roles(allowed_roles)
    return bool(u_roles.intersection(a_roles))


def require_role(user_roles: Union[str, Iterable[Union[str, RoleEnum]]],
                 allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> bool:
    """Strict check: returns True if allowed, False otherwise."""
    return has_role(user_roles, allowed_roles)


def get_role_redirect_url(user_roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> str:
    """Returns the primary dashboard URL for the primary role."""
    u_roles = normalize_roles(user_roles)
    if RoleEnum.ADMIN.value in u_roles:
        return "/admin/dashboard/"
    if RoleEnum.DOCTOR.value in u_roles:
        return "/doctor/dashboard/"
    if RoleEnum.PATIENT.value in u_roles:
        return "/patient/dashboard/"
    if RoleEnum.RECEPTIONIST.value in u_roles:
        return "/admin/dashboard/"
    return "/login/"

