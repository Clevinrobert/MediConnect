"""
Identity Service Models
Authoritative User, Role, and UserRole schemas for MediConnect.
Mapped strictly to 'users', 'roles', and 'user_roles' tables.
"""

from .database import init_django

# Ensure Django is initialized before model class definition
init_django()

from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager


class UserManager(BaseUserManager):
    """Custom user manager supporting email and username creation with role provisioning."""

    def create_user(self, username, email, password=None, **extra_fields):
        if not username:
            raise ValueError("The Username field is mandatory.")
        if not email:
            raise ValueError("The Email field is mandatory.")

        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_verified", True)

        user = self.create_user(username, email, password, **extra_fields)

        admin_role, _ = Role.objects.get_or_create(
            role_name="ADMIN",
            defaults={"description": "Hospital system administrator with global operational authority"}
        )
        UserRole.objects.get_or_create(user=user, role=admin_role)
        return user


class Role(models.Model):
    """
    Hospital system roles.
    Canonical set: PATIENT, DOCTOR, ADMIN, RECEPTIONIST.
    """
    id = models.BigAutoField(primary_key=True)
    role_name = models.CharField(max_length=50, unique=True, db_index=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        app_label = "src"
        db_table = "roles"
        verbose_name = "Role"
        verbose_name_plural = "Roles"
        ordering = ["role_name"]

    def __str__(self):
        return self.role_name


class User(AbstractBaseUser, PermissionsMixin):
    """
    Primary user identity model mapped to 'users' table.
    Authoritative owner of user credentials, password hash, and status flags.
    """
    id = models.BigAutoField(primary_key=True)
    username = models.CharField(max_length=150, unique=True, db_index=True)
    email = models.EmailField(unique=True, db_index=True)
    password = models.CharField(max_length=255, db_column="password_hash")
    phone = models.CharField(max_length=20, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    roles = models.ManyToManyField(
        Role,
        through="UserRole",
        through_fields=("user", "role"),
        related_name="users",
        blank=True
    )

    objects = UserManager()

    USERNAME_FIELD = "username"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        app_label = "src"
        db_table = "users"
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.username} ({self.email})"

    @property
    def role_names(self) -> list[str]:
        """Returns list of assigned role names in uppercase."""
        return [r.role_name.upper() for r in self.roles.all()]

    def has_role(self, role_name: str) -> bool:
        """Returns True if user has the specified role or is superuser."""
        if self.is_superuser:
            return True
        return role_name.upper() in self.role_names


class UserRole(models.Model):
    """
    Association table mapping users to roles with audit tracking.
    """
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        db_column="user_id",
        related_name="user_role_mappings"
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        db_column="role_id",
        related_name="role_user_mappings"
    )
    assigned_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="assigned_by",
        related_name="assigned_roles"
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "src"
        db_table = "user_roles"
        unique_together = ("user", "role")
        verbose_name = "User Role Assignment"
        verbose_name_plural = "User Role Assignments"

    def __str__(self):
        return f"{self.user.username} -> {self.role.role_name}"
