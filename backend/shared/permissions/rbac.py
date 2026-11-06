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
             allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]],
             allow_admin: bool = True) -> bool:
    """
    Checks if the user has any of the allowed roles.
    Admins satisfy general administrative checks, but clinical privacy boundaries
    require explicit role matching when allow_admin=False.
    """
    u_roles = normalize_roles(user_roles)
    
    # Admin has access to administrative and operational features
    if allow_admin and RoleEnum.ADMIN.value in u_roles:
        return True

    a_roles = normalize_roles(allowed_roles)
    return bool(u_roles.intersection(a_roles))


def require_role(user_roles: Union[str, Iterable[Union[str, RoleEnum]]],
                 allowed_roles: Union[str, Iterable[Union[str, RoleEnum]]],
                 allow_admin: bool = True) -> bool:
    """Strict check: returns True if allowed, False otherwise."""
    return has_role(user_roles, allowed_roles, allow_admin=allow_admin)


def can_access_clinical_data(user_roles: Union[str, Iterable[Union[str, RoleEnum]]],
                             is_assigned_doctor: bool = False,
                             is_patient_owner: bool = False) -> bool:
    """
    Clinical Privacy Invariant (BRD Requirement):
    Administrators and Receptionists must NOT receive unrestricted access to
    confidential consultation notes, diagnoses, or clinical records.
    Only the assigned Doctor or the Patient themselves can access.
    """
    if is_patient_owner or is_assigned_doctor:
        return True
    return False


def get_role_redirect_url(user_roles: Union[str, Iterable[Union[str, RoleEnum]]]) -> str:
    """Returns the primary dashboard URL for the primary role."""
    u_roles = normalize_roles(user_roles)
    if RoleEnum.ADMIN.value in u_roles:
        return "/admin/dashboard/"
    if RoleEnum.DOCTOR.value in u_roles:
        return "/doctor/dashboard/"
    if RoleEnum.RECEPTIONIST.value in u_roles:
        return "/receptionist/dashboard/"
    if RoleEnum.PATIENT.value in u_roles:
        return "/patient/dashboard/"
    return "/login/"

