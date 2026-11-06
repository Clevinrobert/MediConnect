"""
Core Views
Foundation controllers for application landing and role-protected dashboards.
"""

from functools import wraps
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from shared.permissions.rbac import RoleEnum, has_role, get_role_redirect_url


def role_required(*allowed_roles):
    """
    Decorator enforcing that the logged-in user possesses at least one of the allowed roles.
    Admins are always granted access.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/login/?next={request.path}")

            user_roles = request.user.role_names
            if not has_role(user_roles, allowed_roles):
                messages.error(
                    request,
                    f"Access Denied: Your account role does not have permission to access the {', '.join(allowed_roles)} portal."
                )
                return redirect(get_role_redirect_url(user_roles))

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


def landing_view(request):
    """Landing route. If authenticated, directs user to their specific portal."""
    if request.user.is_authenticated:
        return redirect(get_role_redirect_url(request.user.role_names))
    return redirect("/login/")


@login_required
@role_required(RoleEnum.PATIENT.value)
def patient_dashboard_view(request):
    """Placeholder dashboard for Patients."""
    context = {
        "title": "Patient Portal",
        "user": request.user,
        "roles": request.user.role_names,
    }
    return render(request, "patient/dashboard.html", context)


@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_dashboard_view(request):
    """Placeholder dashboard for Doctors."""
    context = {
        "title": "Doctor Portal",
        "user": request.user,
        "roles": request.user.role_names,
    }
    return render(request, "doctor/dashboard.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_dashboard_view(request):
    """Placeholder dashboard for Hospital Administrators."""
    context = {
        "title": "Hospital Administration Portal",
        "user": request.user,
        "roles": request.user.role_names,
    }
    return render(request, "admin/dashboard.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
def receptionist_dashboard_view(request):
    """Placeholder dashboard for Hospital Receptionists."""
    context = {
        "title": "Receptionist Portal",
        "user": request.user,
        "roles": request.user.role_names,
    }
    return render(request, "receptionist/dashboard.html", context)

