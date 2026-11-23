"""
User Service
Shared user management and profile retrieval service used across
web views and API dependencies.
"""

from typing import Optional, Dict, Any, List
from django.db import transaction
from django.db.models import Q
from .auth_service import AuthService
from ..permissions.rbac import RoleEnum
from ..utils.validators import validate_email_format, validate_username_format, validate_password_strength


class UserService:
    """Centralized user operations and data access."""

    @staticmethod
    def _serialize_user(user) -> Dict[str, Any]:
        """Serializes user model to dictionary format."""
        roles = [r.role_name for r in user.roles.all()]
        has_doc = hasattr(user, "doctor_profile")
        has_pat = hasattr(user, "patient_profile")
        has_rec = hasattr(user, "receptionist_profile")
        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "phone": user.phone or "",
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "is_staff": user.is_staff,
            "roles": roles,
            "has_doctor_profile": has_doc,
            "doctor_profile_id": user.doctor_profile.id if has_doc else None,
            "has_patient_profile": has_pat,
            "patient_profile_id": user.patient_profile.id if has_pat else None,
            "has_receptionist_profile": has_rec,
            "receptionist_profile_id": user.receptionist_profile.id if has_rec else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "updated_at": user.updated_at.isoformat() if user.updated_at else None,
        }

    @staticmethod
    def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves user profile and assigned roles by user ID."""
        try:
            from apps.accounts.models import User
            user = (
                User.objects.filter(id=user_id)
                .prefetch_related("roles")
                .select_related("doctor_profile", "patient_profile", "receptionist_profile")
                .first()
            )
            if not user:
                return None
            return UserService._serialize_user(user)
        except Exception:
            return None

    @staticmethod
    def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
        """Retrieves user profile by username."""
        try:
            from apps.accounts.models import User
            user = (
                User.objects.filter(username=username)
                .prefetch_related("roles")
                .select_related("doctor_profile", "patient_profile", "receptionist_profile")
                .first()
            )
            if not user:
                return None
            return UserService._serialize_user(user)
        except Exception:
            return None

    @staticmethod
    def authenticate_credentials(username_or_email: str, password: str) -> Optional[Dict[str, Any]]:
        """Authenticates user against hashed password and returns profile if valid."""
        try:
            from apps.accounts.models import User
            user = User.objects.filter(
                Q(username=username_or_email) | Q(email=username_or_email)
            ).first()
            if not user or not user.is_active:
                return None
            if AuthService.verify_password(password, user.password):
                roles = [r.role_name for r in user.roles.all()]
                return {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "roles": roles,
                    "is_active": user.is_active,
                    "is_verified": user.is_verified,
                }
            return None
        except Exception:
            return None

    # -------------------------------------------------------------------------
    # Administrative User Management (Phase 5C)
    # -------------------------------------------------------------------------

    @staticmethod
    def list_users(
        query: Optional[str] = None,
        role: Optional[str] = None,
        is_active: Optional[bool] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """Lists hospital users with filtering and search."""
        from apps.accounts.models import User

        qs = (
            User.objects.all()
            .prefetch_related("roles")
            .select_related("doctor_profile", "patient_profile", "receptionist_profile")
            .order_by("-created_at")
        )

        if query:
            clean_q = query.strip()
            qs = qs.filter(
                Q(username__icontains=clean_q)
                | Q(email__icontains=clean_q)
                | Q(phone__icontains=clean_q)
            )

        if role:
            clean_role = role.strip().upper()
            if clean_role != "ALL":
                qs = qs.filter(roles__role_name__iexact=clean_role)

        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        return [UserService._serialize_user(u) for u in qs.distinct()[offset:offset + limit]]

    @staticmethod
    def admin_create_user(
        username: str,
        email: str,
        password: str,
        roles: List[str],
        phone: Optional[str] = "",
        is_active: bool = True,
        is_verified: bool = False,
        assigned_by_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Creates a new user account with designated roles and initializes
        corresponding domain profile records within an atomic transaction.
        """
        from apps.accounts.models import User, Role, UserRole
        from apps.core.models import PatientProfile, DoctorProfile, ReceptionistProfile

        clean_username = username.strip()
        clean_email = email.strip().lower()

        is_valid_user, user_err = validate_username_format(clean_username)
        if not is_valid_user:
            raise ValueError(f"Invalid username: {user_err}")

        is_valid_email, email_err = validate_email_format(clean_email)
        if not is_valid_email:
            raise ValueError(f"Invalid email: {email_err}")

        is_valid_pwd, pwd_err = validate_password_strength(password)
        if not is_valid_pwd:
            raise ValueError(f"Invalid password: {pwd_err}")

        if User.objects.filter(username__iexact=clean_username).exists():
            raise ValueError(f"A user with username '{clean_username}' already exists.")

        if User.objects.filter(email__iexact=clean_email).exists():
            raise ValueError(f"A user with email '{clean_email}' already exists.")

        # Validate requested roles
        valid_role_names = [r.value for r in RoleEnum]
        clean_roles = [r.strip().upper() for r in roles if r.strip()]
        if not clean_roles:
            raise ValueError("At least one valid role must be assigned.")

        for r in clean_roles:
            if r not in valid_role_names:
                raise ValueError(f"Invalid role '{r}'. Permitted roles: {valid_role_names}")

        with transaction.atomic():
            user = User(
                username=clean_username,
                email=clean_email,
                phone=phone.strip() if phone else "",
                is_active=is_active,
                is_verified=is_verified,
            )
            user.set_password(password)
            user.save()

            # Assign roles
            assigned_by_user = User.objects.filter(id=assigned_by_id).first() if assigned_by_id else None
            for r_name in clean_roles:
                role_obj = Role.objects.filter(role_name=r_name).first()
                if role_obj:
                    UserRole.objects.create(
                        user=user,
                        role=role_obj,
                        assigned_by=assigned_by_user
                    )

            # Auto-provision corresponding domain profiles
            if RoleEnum.PATIENT.value in clean_roles:
                PatientProfile.objects.get_or_create(user=user)

            if RoleEnum.DOCTOR.value in clean_roles:
                DoctorProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        "license_number": f"DOC-LIC-{user.id:04d}",
                        "consultation_fee": 100.00,
                        "is_active": is_active,
                    }
                )

            if RoleEnum.RECEPTIONIST.value in clean_roles:
                ReceptionistProfile.objects.get_or_create(
                    user=user,
                    defaults={"staff_id": f"REC-STAFF-{user.id:04d}"}
                )

        user.refresh_from_db()
        return UserService._serialize_user(user)

    @staticmethod
    def admin_update_user(
        user_id: int,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        roles: Optional[List[str]] = None,
        is_active: Optional[bool] = None,
        is_verified: Optional[bool] = None,
        requesting_user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Updates user account details and synchronizes role assignments."""
        from apps.accounts.models import User, Role, UserRole
        from apps.core.models import PatientProfile, DoctorProfile, ReceptionistProfile

        user = User.objects.filter(id=user_id).first()
        if not user:
            raise ValueError(f"User with ID {user_id} does not exist.")

        # Guard against admin self-deactivation
        if is_active is False and requesting_user_id == user.id:
            raise ValueError("Administrators cannot deactivate their own active account.")

        with transaction.atomic():
            if email is not None:
                clean_email = email.strip().lower()
                is_valid_email, email_err = validate_email_format(clean_email)
                if not is_valid_email:
                    raise ValueError(f"Invalid email: {email_err}")
                if User.objects.filter(email__iexact=clean_email).exclude(id=user.id).exists():
                    raise ValueError(f"A user with email '{clean_email}' already exists.")
                user.email = clean_email

            if phone is not None:
                user.phone = phone.strip()

            if is_active is not None:
                user.is_active = is_active
                # Synchronize doctor profile active status if doctor profile exists
                if hasattr(user, "doctor_profile"):
                    user.doctor_profile.is_active = is_active
                    user.doctor_profile.save(update_fields=["is_active"])

            if is_verified is not None:
                user.is_verified = is_verified

            user.save()

            # Synchronize roles if provided
            if roles is not None:
                valid_role_names = [r.value for r in RoleEnum]
                clean_roles = [r.strip().upper() for r in roles if r.strip()]
                if not clean_roles:
                    raise ValueError("At least one valid role must be assigned.")
                for r in clean_roles:
                    if r not in valid_role_names:
                        raise ValueError(f"Invalid role '{r}'. Permitted roles: {valid_role_names}")

                # Ensure requesting admin doesn't remove their own ADMIN role
                if requesting_user_id == user.id and RoleEnum.ADMIN.value not in clean_roles:
                    raise ValueError("Administrators cannot remove the ADMIN role from their own account.")

                UserRole.objects.filter(user=user).delete()
                assigned_by_user = User.objects.filter(id=requesting_user_id).first() if requesting_user_id else None
                for r_name in clean_roles:
                    role_obj = Role.objects.filter(role_name=r_name).first()
                    if role_obj:
                        UserRole.objects.create(
                            user=user,
                            role=role_obj,
                            assigned_by=assigned_by_user
                        )

                # Provision profiles if new roles were added
                if RoleEnum.PATIENT.value in clean_roles and not hasattr(user, "patient_profile"):
                    PatientProfile.objects.get_or_create(user=user)
                if RoleEnum.DOCTOR.value in clean_roles and not hasattr(user, "doctor_profile"):
                    DoctorProfile.objects.get_or_create(
                        user=user,
                        defaults={"license_number": f"DOC-LIC-{user.id:04d}", "is_active": user.is_active}
                    )
                if RoleEnum.RECEPTIONIST.value in clean_roles and not hasattr(user, "receptionist_profile"):
                    ReceptionistProfile.objects.get_or_create(
                        user=user,
                        defaults={"staff_id": f"REC-STAFF-{user.id:04d}"}
                    )

        user.refresh_from_db()
        return UserService._serialize_user(user)

    @staticmethod
    def toggle_user_status(user_id: int, is_active: bool, requesting_user_id: Optional[int] = None) -> Dict[str, Any]:
        """Toggles user active/deactivated status with self-deactivation guard."""
        return UserService.admin_update_user(
            user_id=user_id,
            is_active=is_active,
            requesting_user_id=requesting_user_id
        )

