"""
Role-Based Access Control (RBAC) Module
Authoritative system roles and permission hierarchy for Identity Service.
Preserves existing role definitions, normalization, and redirect behaviors.
"""

from enum import Enum
from typing import Iterable, Union, Set, List


class RoleEnum(str, Enum):
    """Authoritative role definitions for MediConnect."""
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    ADMIN = "ADMIN"
    RECEPTIONIST = "RECEPTIONIST"

    @classmethod
    def all_roles(cls) -> List[str]:
        return [role.value for role in cls]


def normalize_roles(roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> Set[str]:
    """Converts a role string or iterable of roles into an uppercase string set."""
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
             allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]],
             allow_admin: bool = True) -> bool:
    """
    Checks if the user possesses any of the permitted roles.
    Admins satisfy general operational checks unless allow_admin=False enforces role isolation.
    """
    u_roles = normalize_roles(user_roles)
    if allow_admin and RoleEnum.ADMIN.value in u_roles:
        return True
    a_roles = normalize_roles(allowed_roles)
    return bool(u_roles.intersection(a_roles))


def require_role(user_roles: Union[str, Iterable[Union[str, RoleEnum]]],
                 allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]],
                 allow_admin: bool = True) -> bool:
    """Strict check: returns True if allowed, False otherwise."""
    return has_role(user_roles, allowed_roles, allow_admin=allow_admin)


def get_role_redirect_url(user_roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> str:
    """
    Preserves existing role-based post-login redirect routing.
    Hierarchy: ADMIN -> DOCTOR -> PATIENT -> RECEPTIONIST.
    """
    roles = normalize_roles(user_roles)
    if RoleEnum.ADMIN.value in roles:
        return "/admin/dashboard/"
    elif RoleEnum.DOCTOR.value in roles:
        return "/doctor/dashboard/"
    elif RoleEnum.PATIENT.value in roles:
        return "/patient/dashboard/"
    elif RoleEnum.RECEPTIONIST.value in roles:
        return "/receptionist/dashboard/"
    return "/login/"

