"""
Core Views
Controllers for landing, role-protected dashboards, user profiles, doctor directory,
and administrative department management.
"""

from functools import wraps
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from shared.permissions.rbac import RoleEnum, has_role, get_role_redirect_url
from shared.services.department_service import DepartmentService
from shared.services.profile_service import ProfileService


def role_required(*allowed_roles):
    """
    Decorator enforcing that the logged-in user possesses at least one of the allowed roles.
    Admins are always granted operational access unless clinical privacy restricts it.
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
                    f"Access Denied: Your account role does not have permission to access this portal."
                )
                return redirect(get_role_redirect_url(user_roles))

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


def landing_view(request):
    """Landing route. Directs authenticated user to their role portal."""
    if request.user.is_authenticated:
        return redirect(get_role_redirect_url(request.user.role_names))
    return redirect("/login/")


# -----------------------------------------------------------------------------
# Dashboards
# -----------------------------------------------------------------------------
@login_required
@role_required(RoleEnum.PATIENT.value)
def patient_dashboard_view(request):
    """Patient Portal Dashboard with profile readiness and quick action links."""
    profile = ProfileService.get_or_create_patient_profile(request.user.id)
    departments = DepartmentService.list_departments()
    context = {
        "title": "Patient Portal",
        "user": request.user,
        "profile": profile,
        "departments_count": len(departments),
        "roles": request.user.role_names,
    }
    return render(request, "patient/dashboard.html", context)


@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_dashboard_view(request):
    """Doctor Portal Dashboard with clinical profile summary and schedule oversight."""
    profile = ProfileService.get_or_create_doctor_profile(request.user.id)
    context = {
        "title": "Doctor Portal",
        "user": request.user,
        "profile": profile,
        "roles": request.user.role_names,
    }
    return render(request, "doctor/dashboard.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_dashboard_view(request):
    """Hospital Administration Hub with operational metrics."""
    from apps.accounts.models import User
    from apps.core.models import Department, DoctorProfile

    departments = DepartmentService.list_departments()
    total_users = User.objects.count()
    active_doctors = DoctorProfile.objects.filter(is_active=True).count()

    context = {
        "title": "Hospital Administration Portal",
        "user": request.user,
        "departments_count": len(departments),
        "total_users": total_users,
        "active_doctors": active_doctors,
        "roles": request.user.role_names,
    }
    return render(request, "admin/dashboard.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
def receptionist_dashboard_view(request):
    """Receptionist Portal Dashboard for patient intake and appointment handling."""
    profile = ProfileService.get_or_create_receptionist_profile(request.user.id)
    context = {
        "title": "Receptionist Portal",
        "user": request.user,
        "profile": profile,
        "roles": request.user.role_names,
    }
    return render(request, "receptionist/dashboard.html", context)


# -----------------------------------------------------------------------------
# Profiles & Directories (Phase 2)
# -----------------------------------------------------------------------------
@login_required
@role_required(RoleEnum.PATIENT.value)
def patient_profile_view(request):
    """View and update authenticated patient's demographics and health history."""
    if request.method == "POST":
        data = {
            "phone": request.POST.get("phone", ""),
            "date_of_birth": request.POST.get("date_of_birth") or None,
            "gender": request.POST.get("gender", ""),
            "blood_group": request.POST.get("blood_group", "UNKNOWN"),
            "emergency_contact_name": request.POST.get("emergency_contact_name", ""),
            "emergency_contact_phone": request.POST.get("emergency_contact_phone", ""),
            "address": request.POST.get("address", ""),
            "medical_history_summary": request.POST.get("medical_history_summary", ""),
        }
        ProfileService.update_patient_profile(request.user.id, **data)
        messages.success(request, "Your health profile has been updated successfully.")
        return redirect("/patient/profile/")

    profile = ProfileService.get_or_create_patient_profile(request.user.id)
    blood_groups = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "UNKNOWN"]
    context = {
        "profile": profile,
        "blood_groups": blood_groups,
    }
    return render(request, "patient/profile.html", context)


@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_profile_view(request):
    """View and update authenticated doctor's qualifications, bio, and fees."""
    if request.method == "POST":
        speciality_ids = request.POST.getlist("speciality_ids")
        data = {
            "license_number": request.POST.get("license_number", ""),
            "department_id": int(request.POST.get("department_id")) if request.POST.get("department_id") else None,
            "consultation_fee": float(request.POST.get("consultation_fee", 0.00)),
            "years_of_experience": int(request.POST.get("years_of_experience", 0)),
            "qualifications": request.POST.get("qualifications", ""),
            "bio": request.POST.get("bio", ""),
            "is_available_for_telehealth": request.POST.get("is_available_for_telehealth") == "1",
            "speciality_ids": [int(s) for s in speciality_ids if s.isdigit()],
        }
        ProfileService.update_doctor_profile(request.user.id, **data)
        messages.success(request, "Doctor credentials and profile updated successfully.")
        return redirect("/doctor/profile/")

    profile = ProfileService.get_or_create_doctor_profile(request.user.id)
    departments = DepartmentService.list_departments()
    all_specialities = DepartmentService.list_specialities()
    assigned_speciality_ids = [s["id"] for s in profile.get("specialities", [])]

    context = {
        "profile": profile,
        "departments": departments,
        "all_specialities": all_specialities,
        "assigned_speciality_ids": assigned_speciality_ids,
    }
    return render(request, "doctor/profile.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
def receptionist_profile_view(request):
    """View and update front-desk staff details."""
    from apps.core.models import ReceptionistProfile

    profile_data = ProfileService.get_or_create_receptionist_profile(request.user.id)
    if request.method == "POST":
        rec = ReceptionistProfile.objects.filter(user_id=request.user.id).first()
        if rec:
            rec.desk_location = request.POST.get("desk_location", "").strip()
            rec.shift_details = request.POST.get("shift_details", "").strip()
            rec.save()
            messages.success(request, "Staff profile updated.")
            return redirect("/receptionist/profile/")

    context = {
        "profile": profile_data,
    }
    return render(request, "receptionist/profile.html", context)


@login_required
def doctors_directory_view(request):
    """
    Search and filter hospital doctors.
    Accessible to Patients, Doctors, Receptionists, and Administrators.
    """
    query = request.GET.get("q", "").strip()
    dept_id = request.GET.get("department")
    spec_id = request.GET.get("speciality")
    telehealth_only = request.GET.get("telehealth") == "1"

    parsed_dept = int(dept_id) if dept_id and dept_id.isdigit() else None
    parsed_spec = int(spec_id) if spec_id and spec_id.isdigit() else None

    doctors = ProfileService.search_doctors(
        query=query if query else None,
        department_id=parsed_dept,
        speciality_id=parsed_spec,
        telehealth_only=telehealth_only
    )
    departments = DepartmentService.list_departments()
    specialities = DepartmentService.list_specialities()

    context = {
        "doctors": doctors,
        "departments": departments,
        "specialities": specialities,
        "query": query,
        "selected_department": dept_id or "",
        "selected_speciality": spec_id or "",
        "telehealth_only": telehealth_only,
    }
    return render(request, "patient/doctors.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_departments_view(request):
    """Manage hospital clinical departments and specialities."""
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "create_department":
                name = request.POST.get("name", "")
                code = request.POST.get("code", "")
                desc = request.POST.get("description", "")
                DepartmentService.create_department(name, code, desc)
                messages.success(request, f"Department '{name}' created successfully.")
            elif action == "create_speciality":
                dept_id = int(request.POST.get("department_id"))
                name = request.POST.get("name", "")
                code = request.POST.get("code", "")
                desc = request.POST.get("description", "")
                DepartmentService.create_speciality(name, code, dept_id, desc)
                messages.success(request, f"Speciality '{name}' created successfully.")
        except Exception as e:
            messages.error(request, f"Failed to perform action: {str(e)}")
        return redirect("/admin/departments/")

    departments = DepartmentService.list_departments()
    specialities = DepartmentService.list_specialities()

    context = {
        "departments": departments,
        "specialities": specialities,
    }
    return render(request, "admin/departments.html", context)
