"""
User Service
Authoritative user management, credential validation, and admin provisioning.
Mapped directly to 'users', 'roles', and 'user_roles' tables.
"""

from typing import Optional, Dict, Any, List
from django.db import transaction
from django.db.models import Q

from ..models import User, Role, UserRole
from ..security import SecurityService
from ..rbac import RoleEnum


class UserService:
    """Centralized user operations and data access."""

    @staticmethod
    def _serialize_user(user) -> Dict[str, Any]:
        """Serializes User model to dictionary representation."""
        roles = user.role_names
        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "phone": user.phone or "",
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "is_staff": user.is_staff,
            "roles": roles,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "updated_at": user.updated_at.isoformat() if user.updated_at else None,
        }

    @staticmethod
    def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves user profile and assigned roles by user ID."""
        try:
            user = User.objects.filter(id=user_id).prefetch_related("roles").first()
            if not user:
                return None
            return UserService._serialize_user(user)
        except Exception:
            return None

    @staticmethod
    def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
        """Retrieves user profile by username."""
        try:
            user = User.objects.filter(username=username).prefetch_related("roles").first()
            if not user:
                return None
            return UserService._serialize_user(user)
        except Exception:
            return None

    @staticmethod
    def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
        """Retrieves user profile by email."""
        try:
            user = User.objects.filter(email__iexact=email.strip()).prefetch_related("roles").first()
            if not user:
                return None
            return UserService._serialize_user(user)
        except Exception:
            return None

    @staticmethod
    def authenticate_credentials(username_or_email: str, plain_password: str) -> Optional[Dict[str, Any]]:
        """
        Authenticates user against PBKDF2-SHA256 password hash.
        Supports both username and email identifier resolution.
        """
        identifier = username_or_email.strip()
        user = None

        if "@" in identifier:
            user = User.objects.filter(email__iexact=identifier).prefetch_related("roles").first()
        else:
            user = User.objects.filter(username=identifier).prefetch_related("roles").first()

        if not user:
            return None

        if not SecurityService.verify_password(plain_password, user.password):
            return None

        if not user.is_active:
            return None

        return UserService._serialize_user(user)

    @staticmethod
    def list_users(
        query: Optional[str] = None,
        role: Optional[str] = None,
        is_active: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Lists users with filtering and pagination."""
        qs = User.objects.prefetch_related("roles").all()

        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        if role:
            qs = qs.filter(roles__role_name__iexact=role.strip())

        if query:
            clean_q = query.strip()
            qs = qs.filter(
                Q(username__icontains=clean_q) |
                Q(email__icontains=clean_q) |
                Q(phone__icontains=clean_q)
            )

        qs = qs.distinct().order_by("-created_at")[offset : offset + limit]
        return [UserService._serialize_user(u) for u in qs]

    @staticmethod
    def admin_create_user(
        username: str,
        email: str,
        password: str,
        roles: List[str],
        phone: Optional[str] = None,
        is_active: bool = True,
        is_verified: bool = False,
        assigned_by_user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Provisions a new hospital user account with specified roles."""
        clean_user = username.strip()
        clean_email = email.strip()

        if not SecurityService.validate_username_format(clean_user):
            raise ValueError(f"Invalid username '{clean_user}'. Must be 3-150 characters (alphanumeric, dot, hyphen, underscore).")

        if not SecurityService.validate_email_format(clean_email):
            raise ValueError(f"Invalid email address '{clean_email}'.")

        is_pw_valid, pw_err = SecurityService.validate_password_strength(password)
        if not is_pw_valid:
            raise ValueError(pw_err)

        if User.objects.filter(username=clean_user).exists():
            raise ValueError(f"Username '{clean_user}' is already taken.")

        if User.objects.filter(email__iexact=clean_email).exists():
            raise ValueError(f"Email '{clean_email}' is already registered.")

        # Validate requested roles
        valid_role_names = [r.value for r in RoleEnum]
        clean_roles = []
        for r in roles:
            norm = r.strip().upper()
            if norm not in valid_role_names:
                raise ValueError(f"Invalid role '{r}'. Permitted roles: {', '.join(valid_role_names)}.")
            clean_roles.append(norm)

        hashed_password = SecurityService.hash_password(password)

        with transaction.atomic():
            assigned_by = None
            if assigned_by_user_id:
                assigned_by = User.objects.filter(id=assigned_by_user_id).first()

            user = User.objects.create(
                username=clean_user,
                email=clean_email,
                password=hashed_password,
                phone=phone.strip() if phone else None,
                is_active=is_active,
                is_verified=is_verified,
                is_staff=RoleEnum.ADMIN.value in clean_roles,
                is_superuser=False
            )

            for role_name in set(clean_roles):
                role_obj, _ = Role.objects.get_or_create(role_name=role_name)
                UserRole.objects.create(user=user, role=role_obj, assigned_by=assigned_by)

            return UserService._serialize_user(user)

    @staticmethod
    def admin_update_user(
        user_id: int,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        roles: Optional[List[str]] = None,
        is_active: Optional[bool] = None,
        is_verified: Optional[bool] = None,
        assigned_by_user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Updates user account details and roles."""
        with transaction.atomic():
            user = User.objects.select_for_update().filter(id=user_id).first()
            if not user:
                raise ValueError(f"User with ID {user_id} not found.")

            if email is not None:
                clean_email = email.strip()
                if not SecurityService.validate_email_format(clean_email):
                    raise ValueError(f"Invalid email address '{clean_email}'.")
                if User.objects.filter(email__iexact=clean_email).exclude(id=user_id).exists():
                    raise ValueError(f"Email '{clean_email}' is already in use by another account.")
                user.email = clean_email

            if phone is not None:
                user.phone = phone.strip() if phone else None

            if is_active is not None:
                user.is_active = is_active

            if is_verified is not None:
                user.is_verified = is_verified

            if roles is not None:
                valid_roles = [r.value for r in RoleEnum]
                clean_roles = [r.strip().upper() for r in roles]
                for r in clean_roles:
                    if r not in valid_roles:
                        raise ValueError(f"Invalid role '{r}'. Permitted: {', '.join(valid_roles)}.")

                assigned_by = User.objects.filter(id=assigned_by_user_id).first() if assigned_by_user_id else None
                UserRole.objects.filter(user=user).delete()

                for r_name in set(clean_roles):
                    r_obj, _ = Role.objects.get_or_create(role_name=r_name)
                    UserRole.objects.create(user=user, role=r_obj, assigned_by=assigned_by)

                user.is_staff = RoleEnum.ADMIN.value in clean_roles

            user.save()
            return UserService._serialize_user(user)

    @staticmethod
    def set_user_status(user_id: int, is_active: bool, requesting_user_id: int) -> Dict[str, Any]:
        """
        Activates or deactivates a user.
        Enforces self-deactivation guard: Administrators cannot deactivate their own account.
        """
        if user_id == requesting_user_id and not is_active:
            raise ValueError("Administrators cannot deactivate their own account to prevent lockout.")

        with transaction.atomic():
            user = User.objects.select_for_update().filter(id=user_id).first()
            if not user:
                raise ValueError(f"User with ID {user_id} not found.")

            user.is_active = is_active
            user.save(update_fields=["is_active", "updated_at"])
            return UserService._serialize_user(user)

    @staticmethod
    def register_patient_user(
        username: str,
        email: str,
        password: str,
        phone: Optional[str] = None
    ) -> Dict[str, Any]:
        """Self-service registration for PATIENT role."""
        return UserService.admin_create_user(
            username=username,
            email=email,
            password=password,
            roles=[RoleEnum.PATIENT.value],
            phone=phone,
            is_active=True,
            is_verified=False
        )

