"""
User Service
Shared user management and profile retrieval service used across
web views and API dependencies.
"""

from typing import Optional, Dict, Any, List
from .auth_service import AuthService
from ..permissions.rbac import RoleEnum


class UserService:
    """Centralized user operations and data access."""

    @staticmethod
    def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves user profile and assigned roles by user ID."""
        try:
            from apps.accounts.models import User
            user = User.objects.filter(id=user_id).first()
            if not user:
                return None
            roles = [r.role_name for r in user.roles.all()]
            return {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "phone": user.phone,
                "is_active": user.is_active,
                "is_verified": user.is_verified,
                "roles": roles,
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "updated_at": user.updated_at.isoformat() if user.updated_at else None,
            }
        except Exception:
            return None

    @staticmethod
    def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
        """Retrieves user profile by username."""
        try:
            from apps.accounts.models import User
            user = User.objects.filter(username=username).first()
            if not user:
                return None
            roles = [r.role_name for r in user.roles.all()]
            return {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "phone": user.phone,
                "is_active": user.is_active,
                "is_verified": user.is_verified,
                "roles": roles,
            }
        except Exception:
            return None

    @staticmethod
    def authenticate_credentials(username_or_email: str, password: str) -> Optional[Dict[str, Any]]:
        """Authenticates user against hashed password and returns profile if valid."""
        try:
            from apps.accounts.models import User
            from django.db.models import Q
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

