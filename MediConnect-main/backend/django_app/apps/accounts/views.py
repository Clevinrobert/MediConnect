"""
Accounts Views
Authentication controllers for login, registration, and logout workflows.
"""

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.views.decorators.http import require_http_methods
from django.utils.http import url_has_allowed_host_and_scheme
from .models import User, Role, UserRole
from shared.utils.validators import (
    validate_email_format,
    validate_username_format,
    validate_password_strength,
    validate_phone_format
)
from shared.permissions.rbac import get_role_redirect_url


@require_http_methods(["GET", "POST"])
def login_view(request):
    """
    Unified Patient and Doctor Authentication Controller.
    Restricted to clinical users (Patients and Doctors).
    Administrators are directed to the dedicated Administrator Portal.
    """
    if request.user.is_authenticated:
        return redirect(get_role_redirect_url(request.user.role_names))

    if request.method == "POST":
        username_or_email = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username_or_email or not password:
            messages.error(request, "Please provide both username/email and password.")
            return render(request, "auth/login.html", {"username": username_or_email})

        # Try username or email resolution
        user = None
        if "@" in username_or_email:
            try:
                candidate = User.objects.get(email__iexact=username_or_email)
                user = authenticate(request, username=candidate.username, password=password)
            except User.DoesNotExist:
                user = None
        else:
            user = authenticate(request, username=username_or_email, password=password)
            # Support common demo alias variations (e.g. doctor_smith -> dr_smith)
            if user is None:
                cleaned_user = username_or_email.lower().strip()
                if cleaned_user in ("doctor_smith", "doctor.smith", "dr.smith", "doctorsmith", "doctor"):
                    user = authenticate(request, username="dr_smith", password=password)
                elif cleaned_user in ("patient_john", "patient.john", "patientjohn", "patient"):
                    user = authenticate(request, username="patient_john", password=password)

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive. Please contact the clinic administrator.")
                return render(request, "auth/login.html", {"username": username_or_email})

            # Check if this account is an administrator only
            user_roles = set(user.role_names)
            is_admin = user.is_superuser or user.is_staff or "ADMIN" in user_roles
            is_clinical_or_patient = bool(user_roles.intersection({"PATIENT", "DOCTOR", "RECEPTIONIST"}))

            next_url = request.GET.get("next") or request.POST.get("next")

            if is_admin and not is_clinical_or_patient:
                messages.warning(
                    request,
                    "Administrator credentials detected. Please sign in through the dedicated Hospital Administrator Portal."
                )
                admin_dest = f"/admin-login/?next={next_url}" if next_url else "/admin-login/"
                return redirect(admin_dest)

            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")

            # Safe redirect URL validation (prevention of Open Redirect vulnerabilities)
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect(get_role_redirect_url(user.role_names))
        else:
            messages.error(request, "Invalid username/email or password.")
            return render(request, "auth/login.html", {"username": username_or_email})

    return render(request, "auth/login.html")


@require_http_methods(["GET", "POST"])
def admin_login_view(request):
    """
    Dedicated Hospital Administrator Portal Authentication Controller.
    Restricted strictly to accounts possessing administrative and governance credentials.
    """
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.is_staff or "ADMIN" in request.user.role_names:
            return redirect("/admin/dashboard/")
        return redirect(get_role_redirect_url(request.user.role_names))

    if request.method == "POST":
        username_or_email = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username_or_email or not password:
            messages.error(request, "Please provide administrator credentials.")
            return render(request, "auth/admin_login.html", {"username": username_or_email})

        # Try username or email resolution
        user = None
        if "@" in username_or_email:
            try:
                candidate = User.objects.get(email__iexact=username_or_email)
                user = authenticate(request, username=candidate.username, password=password)
            except User.DoesNotExist:
                user = None
        else:
            user = authenticate(request, username=username_or_email, password=password)
            # Support common demo alias variations (e.g. doctor_smith -> dr_smith)
            if user is None:
                cleaned_user = username_or_email.lower().strip()
                if cleaned_user in ("doctor_smith", "doctor.smith", "dr.smith", "doctorsmith", "doctor"):
                    user = authenticate(request, username="dr_smith", password=password)
                elif cleaned_user in ("patient_john", "patient.john", "patientjohn", "patient"):
                    user = authenticate(request, username="patient_john", password=password)

        if user is not None:
            if not user.is_active:
                messages.error(request, "This administrator account is disabled.")
                return render(request, "auth/admin_login.html", {"username": username_or_email})

            is_admin = user.is_superuser or user.is_staff or "ADMIN" in user.role_names
            if not is_admin:
                messages.error(
                    request,
                    "Access Denied: This portal is strictly restricted to Hospital Administrators. Please sign in via the Patient & Doctor Portal."
                )
                return render(request, "auth/admin_login.html", {"username": username_or_email})

            login(request, user)
            messages.success(request, f"Welcome to the Executive Administration Hub, {user.username}!")

            next_url = request.GET.get("next") or request.POST.get("next")
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect("/admin/dashboard/")
        else:
            messages.error(request, "Invalid administrator credentials.")
            return render(request, "auth/admin_login.html", {"username": username_or_email})

    return render(request, "auth/admin_login.html")


@require_http_methods(["GET", "POST"])
def register_view(request):
    """Handles patient registration and initial role assignment."""
    if request.user.is_authenticated:
        return redirect(get_role_redirect_url(request.user.role_names))

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        context = {
            "username": username,
            "email": email,
            "phone": phone
        }

        # Form validations
        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, "auth/register.html", context)

        valid_u, u_err = validate_username_format(username)
        if not valid_u:
            messages.error(request, u_err)
            return render(request, "auth/register.html", context)

        valid_e, e_err = validate_email_format(email)
        if not valid_e:
            messages.error(request, e_err)
            return render(request, "auth/register.html", context)

        valid_p, p_err = validate_password_strength(password)
        if not valid_p:
            messages.error(request, p_err)
            return render(request, "auth/register.html", context)

        valid_ph, ph_err = validate_phone_format(phone)
        if not valid_ph:
            messages.error(request, ph_err)
            return render(request, "auth/register.html", context)

        # Uniqueness checks
        if User.objects.filter(username=username).exists():
            messages.error(request, "This username is already taken.")
            return render(request, "auth/register.html", context)

        if User.objects.filter(email=email).exists():
            messages.error(request, "An account with this email already exists.")
            return render(request, "auth/register.html", context)

        # Create user
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            phone=phone if phone else None,
            is_active=True,
            is_verified=False
        )

        # Assign default PATIENT role
        patient_role, _ = Role.objects.get_or_create(
            role_name="PATIENT",
            defaults={"description": "Hospital patient seeking appointments and telehealth consultations"}
        )
        UserRole.objects.create(user=user, role=patient_role)

        # Authenticate and login
        login(request, user)
        messages.success(request, "Registration successful! Welcome to MediConnect.")
        return redirect("/patient/dashboard/")

    return render(request, "auth/register.html")


def logout_view(request):
    """Logs out the active session and redirects to login."""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("/login/")


def custom_csrf_failure_view(request, reason=""):
    """
    User-friendly CSRF Failure Handler.
    If the user encounters a token rotation/expiry event on an authentication route
    (/login/, /admin-login/, /register/), safely redirect back with a helpful notification
    instead of displaying an unhandled raw 403 screen.
    """
    path = request.path_info or ""
    if path.startswith("/login"):
        messages.warning(
            request,
            "Your security session expired or was refreshed in another browser tab. Please sign in again."
        )
        return redirect("/login/")
    elif path.startswith("/admin-login") or path.startswith("/admin/login"):
        messages.warning(
            request,
            "Your administrator security token expired or was refreshed in another browser tab. Please sign in again."
        )
        return redirect("/admin-login/")
    elif path.startswith("/register"):
        messages.warning(
            request,
            "Your form security token expired. Please re-enter your registration details."
        )
        return redirect("/register/")

    return render(
        request,
        "auth/csrf_failure.html",
        {"reason": reason, "return_url": path or "/"},
        status=403
    )

