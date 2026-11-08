"""
Accounts Admin Configuration
Registers User, Role, and UserRole models in Django Admin.
"""

from django.contrib import admin
from .models import User, Role, UserRole


class UserRoleInline(admin.TabularInline):
    model = UserRole
    extra = 1
    fk_name = "user"
    autocomplete_fields = ["role"]


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "username", "email", "phone", "is_active", "is_verified", "is_staff", "created_at")
    list_filter = ("is_active", "is_verified", "is_staff", "roles")
    search_fields = ("username", "email", "phone")
    ordering = ("-created_at",)
    inlines = [UserRoleInline]
    fieldsets = (
        ("Authentication & Credentials", {"fields": ("username", "password")}),
        ("Personal & Contact Info", {"fields": ("email", "phone")}),
        ("Permissions & Roles", {"fields": ("is_active", "is_verified", "is_staff", "is_superuser")}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("id", "role_name", "description")
    search_fields = ("role_name", "description")
    ordering = ("role_name",)


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "role", "assigned_by", "assigned_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "role__role_name")
    ordering = ("-assigned_at",)
    readonly_fields = ("assigned_at",)

