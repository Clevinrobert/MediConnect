"""
Core Views
Controllers for landing, role-protected dashboards, user profiles, doctor directory,
department management, doctor scheduling, and appointment booking engines.
"""

from datetime import datetime, date, time, timedelta
from functools import wraps
from django.shortcuts import render, redirect
from django.http import Http404, FileResponse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from shared.permissions.rbac import RoleEnum, has_role, get_role_redirect_url
from shared.services.user_service import UserService
from shared.services.department_service import DepartmentService
from shared.services.profile_service import ProfileService
from shared.services.scheduling_service import SchedulingService
from shared.services.appointment_service import AppointmentService, AppointmentConflictError
from shared.services.consultation_service import ConsultationService
from shared.services.prescription_service import PrescriptionService
from shared.services.prescription_document_service import PrescriptionDocumentService
from shared.services.clinical_audit_service import ClinicalAuditService
from apps.core.forms import (
    ConsultationDocumentationForm,
    ConsultationAmendmentForm,
    PrescriptionDraftForm,
)


def role_required(*allowed_roles, allow_admin: bool = True):
    """
    Decorator enforcing that the logged-in user possesses at least one of the allowed roles.
    Admins are granted operational access unless allow_admin=False enforces role/clinical separation.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if request.path.startswith("/admin/"):
                    return redirect(f"/admin-login/?next={request.path}")
                return redirect(f"/login/?next={request.path}")

            user_roles = request.user.role_names
            if not has_role(user_roles, allowed_roles, allow_admin=allow_admin):
                messages.error(
                    request,
                    "Access Denied: Your account role does not have permission to access this portal."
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
@role_required(RoleEnum.PATIENT.value, allow_admin=False)
def patient_dashboard_view(request):
    """Patient Portal Dashboard with profile readiness, appointment metrics, and quick action links."""
    from apps.core.models import Consultation

    profile = ProfileService.get_or_create_patient_profile(request.user.id)
    departments = DepartmentService.list_departments()
    upcoming_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        upcoming_only=True
    )

    # Calculate active prescriptions count
    prescriptions = PrescriptionService.list_prescriptions(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names
    )
    active_rx_count = len([p for p in prescriptions if p.get("status") == "ISSUED"])

    # Completed consultations / health records count
    pat_id = profile["id"] if isinstance(profile, dict) else profile.id
    completed_consultations_count = Consultation.objects.filter(
        patient_id=pat_id,
        status="COMPLETED"
    ).count()

    context = {
        "title": "Patient Portal Dashboard",
        "user": request.user,
        "profile": profile,
        "departments_count": len(departments),
        "upcoming_count": len(upcoming_apts),
        "prescriptions_count": active_rx_count,
        "completed_consultations_count": completed_consultations_count,
        "roles": request.user.role_names,
    }
    return render(request, "patient/dashboard.html", context)


@login_required
@role_required(RoleEnum.DOCTOR.value, allow_admin=False)
def doctor_dashboard_view(request):
    """
    Doctor Portal Dashboard with clinical profile summary, appointment triage,
    and direct access to the clinical consultation workspace.
    """
    from apps.core.models import Appointment, Consultation

    profile = ProfileService.get_or_create_doctor_profile(request.user.id)
    today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()

    # 1. Appointments scheduled for today
    todays_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        target_date=today
    )

    # 2. Eligible appointments for consultation (today's active visits or active in-progress)
    eligible_map = {}
    for a in todays_apts:
        if a["status"] in ("CONFIRMED", "IN_PROGRESS"):
            eligible_map[a["id"]] = a

    # Include any in-progress consultations from other days
    active_in_progress = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        status="IN_PROGRESS"
    )
    for a in active_in_progress:
        eligible_map[a["id"]] = a

    eligible_apts = list(eligible_map.values())

    # 3. Upcoming future appointments (after today, CONFIRMED or PENDING)
    all_upcoming = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        upcoming_only=True
    )
    upcoming_future = [a for a in all_upcoming if a["appointment_date"] > today.isoformat()]

    # 4. Completed consultations
    completed_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        status="COMPLETED"
    )[:15]

    # Dynamic metrics
    doc_profile_id = profile["id"] if isinstance(profile, dict) else profile.id
    in_progress_count = Consultation.objects.filter(doctor_id=doc_profile_id, status="IN_PROGRESS").count()
    completed_count = Consultation.objects.filter(doctor_id=doc_profile_id, status="COMPLETED").count()
    active_patients_count = (
        Appointment.objects.filter(doctor_id=doc_profile_id).values("patient_id").distinct().count()
    )

    context = {
        "title": "Doctor Portal Dashboard",
        "user": request.user,
        "profile": profile,
        "todays_appointments": todays_apts,
        "eligible_appointments": eligible_apts,
        "upcoming_appointments": upcoming_future,
        "completed_appointments": completed_apts,
        "todays_count": len(todays_apts),
        "eligible_count": len(eligible_apts),
        "upcoming_count": len(upcoming_future),
        "in_progress_count": in_progress_count,
        "completed_count": completed_count,
        "active_patients_count": active_patients_count,
        "roles": request.user.role_names,
    }
    return render(request, "doctor/dashboard.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value, allow_admin=False)
def admin_dashboard_view(request):
    """
    Hospital Administration Hub with real operational metrics and system status.
    Calculated from actual database records without mock data.
    """
    from apps.accounts.models import User
    from apps.core.models import DoctorProfile, PatientProfile, Speciality, Appointment

    today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()

    departments = DepartmentService.list_departments()
    specialities_count = Speciality.objects.filter(is_active=True).count()

    total_users = User.objects.count()
    total_patients = PatientProfile.objects.count()
    active_doctors = DoctorProfile.objects.filter(is_active=True).count()

    appointment_kpis = AppointmentService.get_appointment_kpi_summary()
    total_appointments = appointment_kpis["total_appointments"]
    todays_appointments = appointment_kpis["today_appointments"]
    upcoming_appointments = appointment_kpis["upcoming_appointments"]
    completed_appointments = appointment_kpis["completed_appointments"]
    cancelled_appointments = appointment_kpis["cancelled_appointments"]
    pending_appointments = appointment_kpis["pending_appointments"]
    no_show_appointments = appointment_kpis["no_show_appointments"]

    # Recent operational appointments (operational fields only, zero clinical notes/reasons)
    recent_qs = (
        Appointment.objects.select_related("patient__user", "doctor__user", "doctor__department")
        .order_by("-appointment_date", "-start_time")[:6]
    )
    recent_operational = []
    for a in recent_qs:
        dept_name = a.doctor.department.name if (a.doctor and a.doctor.department) else "General"
        recent_operational.append({
            "id": a.id,
            "appointment_date": a.appointment_date.isoformat(),
            "start_time": a.start_time.strftime("%H:%M"),
            "end_time": a.end_time.strftime("%H:%M"),
            "patient_name": a.patient.user.username if a.patient else "Unknown",
            "doctor_name": f"Dr. {a.doctor.user.username}" if a.doctor else "Unknown",
            "department_name": dept_name,
            "appointment_type": a.appointment_type,
            "status": a.status,
        })

    schedule_kpis = SchedulingService.get_schedule_kpi_summary()

    context = {
        "title": "Hospital Administration Portal",
        "user": request.user,
        "departments_count": len(departments),
        "specialities_count": specialities_count,
        "total_users": total_users,
        "total_patients": total_patients,
        "active_doctors": active_doctors,
        "total_appointments": total_appointments,
        "todays_appointments": todays_appointments,
        "upcoming_appointments": upcoming_appointments,
        "completed_appointments": completed_appointments,
        "cancelled_appointments": cancelled_appointments,
        "pending_appointments": pending_appointments,
        "no_show_appointments": no_show_appointments,
        "appointment_kpis": appointment_kpis,
        "department_breakdown": appointment_kpis["department_breakdown"],
        "doctor_distribution": appointment_kpis["doctor_distribution"],
        "recent_appointments": recent_operational,
        "schedule_kpis": schedule_kpis,
        "roles": request.user.role_names,
    }
    return render(request, "admin/dashboard.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value, allow_admin=False)
def receptionist_dashboard_view(request):
    """Receptionist Portal Dashboard for patient intake and appointment handling."""
    from apps.core.models import Appointment

    profile = ProfileService.get_or_create_receptionist_profile(request.user.id)
    today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
    todays_count = Appointment.objects.filter(appointment_date=today, status="CONFIRMED").count()

    context = {
        "title": "Receptionist Portal",
        "user": request.user,
        "profile": profile,
        "todays_count": todays_count,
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
    """
    Hospital Administrator Department, Speciality, and Doctor Affiliation Management.
    Provides complete lifecycle control: creation, editing, active status toggle,
    relationship validation, and doctor department/speciality assignments.
    """
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "create_department":
                name = request.POST.get("name", "").strip()
                code = request.POST.get("code", "").strip().upper()
                desc = request.POST.get("description", "").strip()
                raw_hod = request.POST.get("head_of_department_id")
                hod_id = int(raw_hod) if raw_hod and raw_hod.isdigit() else None
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true" or "is_active" not in request.POST
                DepartmentService.create_department(
                    name=name,
                    code=code,
                    description=desc,
                    head_of_department_id=hod_id,
                    is_active=is_active
                )
                messages.success(request, f"Department '{name}' ({code}) created successfully.")

            elif action == "edit_department":
                dept_id = int(request.POST.get("department_id"))
                name = request.POST.get("name", "").strip()
                code = request.POST.get("code", "").strip().upper()
                desc = request.POST.get("description", "").strip()
                raw_hod = request.POST.get("head_of_department_id")
                hod_id = int(raw_hod) if raw_hod and raw_hod.isdigit() else None
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true"
                DepartmentService.update_department(
                    department_id=dept_id,
                    name=name,
                    code=code,
                    description=desc,
                    head_of_department_id=hod_id,
                    is_active=is_active
                )
                messages.success(request, f"Department '{name}' ({code}) updated successfully.")

            elif action == "toggle_department_status":
                dept_id = int(request.POST.get("department_id"))
                target_status = request.POST.get("target_status", "").lower() == "true"
                updated_dept = DepartmentService.set_department_status(dept_id, target_status)
                status_label = "Active" if target_status else "Inactive"
                messages.success(request, f"Department '{updated_dept['name']}' status set to {status_label}.")

            elif action == "create_speciality":
                dept_id = int(request.POST.get("department_id"))
                name = request.POST.get("name", "").strip()
                code = request.POST.get("code", "").strip().upper()
                desc = request.POST.get("description", "").strip()
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true" or "is_active" not in request.POST
                DepartmentService.create_speciality(
                    name=name,
                    code=code,
                    department_id=dept_id,
                    description=desc,
                    is_active=is_active
                )
                messages.success(request, f"Speciality '{name}' ({code}) created successfully.")

            elif action == "edit_speciality":
                spec_id = int(request.POST.get("speciality_id"))
                dept_id = int(request.POST.get("department_id"))
                name = request.POST.get("name", "").strip()
                code = request.POST.get("code", "").strip().upper()
                desc = request.POST.get("description", "").strip()
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true"
                DepartmentService.update_speciality(
                    speciality_id=spec_id,
                    name=name,
                    code=code,
                    department_id=dept_id,
                    description=desc,
                    is_active=is_active
                )
                messages.success(request, f"Speciality '{name}' ({code}) updated successfully.")

            elif action == "toggle_speciality_status":
                spec_id = int(request.POST.get("speciality_id"))
                target_status = request.POST.get("target_status", "").lower() == "true"
                updated_spec = DepartmentService.set_speciality_status(spec_id, target_status)
                status_label = "Active" if target_status else "Inactive"
                messages.success(request, f"Speciality '{updated_spec['name']}' status set to {status_label}.")

            elif action == "assign_doctor_department":
                doc_id = int(request.POST.get("doctor_id"))
                raw_dept = request.POST.get("department_id")
                dept_id = int(raw_dept) if raw_dept and raw_dept.isdigit() else None
                res = DepartmentService.assign_doctor_department(doc_id, dept_id)
                messages.success(request, f"{res['doctor_name']} department set to {res['department_name']}.")

            elif action == "assign_doctor_specialities":
                doc_id = int(request.POST.get("doctor_id"))
                raw_specs = request.POST.getlist("speciality_ids")
                spec_ids = [int(s) for s in raw_specs if s.isdigit()]
                raw_prim = request.POST.get("primary_speciality_id")
                prim_id = int(raw_prim) if raw_prim and raw_prim.isdigit() else None
                res = DepartmentService.assign_doctor_specialities(doc_id, spec_ids, prim_id)
                messages.success(request, f"{res['doctor_name']} assigned {res['speciality_count']} specialities.")

            else:
                messages.warning(request, f"Unknown action: '{action}'.")

        except ValueError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Operation failed: {str(e)}")

        redirect_tab = request.POST.get("current_tab", "")
        redirect_url = "/admin/departments/"
        if redirect_tab:
            redirect_url += f"?tab={redirect_tab}"
        return redirect(redirect_url)

    # GET handling with filtering & search
    search_query = request.GET.get("q", "").strip()
    status_filter_raw = request.GET.get("status", "all").strip().lower()
    active_tab = request.GET.get("tab", "departments").strip().lower()

    if status_filter_raw == "active":
        is_active_filter = True
    elif status_filter_raw == "inactive":
        is_active_filter = False
    else:
        is_active_filter = None

    departments = DepartmentService.list_departments(
        is_active=is_active_filter,
        search_query=search_query if search_query else None
    )

    specialities = DepartmentService.list_specialities(
        is_active=is_active_filter,
        search_query=search_query if search_query else None
    )

    all_departments = DepartmentService.list_departments(is_active=None)
    all_specialities = DepartmentService.list_specialities(is_active=None)
    assignable_doctors = DepartmentService.list_assignable_doctors()

    active_dept_count = len([d for d in all_departments if d["is_active"]])
    active_spec_count = len([s for s in all_specialities if s["is_active"]])

    context = {
        "departments": departments,
        "specialities": specialities,
        "all_departments": all_departments,
        "active_departments": [d for d in all_departments if d["is_active"]],
        "all_specialities": all_specialities,
        "active_specialities": [s for s in all_specialities if s["is_active"]],
        "doctors": assignable_doctors,
        "search_query": search_query,
        "status_filter": status_filter_raw,
        "active_tab": active_tab,
        "stats": {
            "total_departments": len(all_departments),
            "active_departments": active_dept_count,
            "inactive_departments": len(all_departments) - active_dept_count,
            "total_specialities": len(all_specialities),
            "active_specialities": active_spec_count,
            "inactive_specialities": len(all_specialities) - active_spec_count,
            "total_doctors": len(assignable_doctors),
        }
    }
    return render(request, "admin/departments.html", context)


# =============================================================================
# Phase 5C: User & Doctor Account Management Views
# =============================================================================

@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_users_view(request):
    """
    Hospital Administrator User Management View.
    Allows listing, searching, filtering, creating, editing, and toggling user accounts.
    Includes protection against self-deactivation.
    """
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "create_user":
                username = request.POST.get("username", "").strip()
                email = request.POST.get("email", "").strip()
                password = request.POST.get("password", "")
                phone = request.POST.get("phone", "").strip()
                roles = request.POST.getlist("roles")
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true" or "is_active" not in request.POST
                is_verified = request.POST.get("is_verified") == "on" or request.POST.get("is_verified") == "true"

                created = UserService.admin_create_user(
                    username=username,
                    email=email,
                    password=password,
                    roles=roles,
                    phone=phone,
                    is_active=is_active,
                    is_verified=is_verified,
                    assigned_by_id=request.user.id,
                )
                messages.success(request, f"User account '{created['username']}' ({created['email']}) created successfully with role(s): {', '.join(created['roles'])}.")

            elif action == "edit_user":
                user_id = int(request.POST.get("user_id"))
                email = request.POST.get("email", "").strip()
                phone = request.POST.get("phone", "").strip()
                roles = request.POST.getlist("roles")
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true"
                is_verified = request.POST.get("is_verified") == "on" or request.POST.get("is_verified") == "true"

                updated = UserService.admin_update_user(
                    user_id=user_id,
                    email=email,
                    phone=phone,
                    roles=roles if roles else None,
                    is_active=is_active,
                    is_verified=is_verified,
                    requesting_user_id=request.user.id,
                )
                messages.success(request, f"User '{updated['username']}' updated successfully.")

            elif action == "toggle_user_status":
                user_id = int(request.POST.get("user_id"))
                target_status = request.POST.get("target_status", "").lower() == "true"
                updated = UserService.toggle_user_status(
                    user_id=user_id,
                    is_active=target_status,
                    requesting_user_id=request.user.id,
                )
                status_str = "activated" if target_status else "deactivated"
                messages.success(request, f"User '{updated['username']}' has been {status_str}.")

            else:
                messages.warning(request, f"Unknown action: '{action}'.")

        except ValueError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"User management action failed: {str(e)}")

        # Preserve query params on redirect
        q = request.POST.get("current_q", "")
        role = request.POST.get("current_role", "")
        status = request.POST.get("current_status", "")
        params = []
        if q:
            params.append(f"q={q}")
        if role:
            params.append(f"role={role}")
        if status:
            params.append(f"status={status}")
        return redirect(f"/admin/users/?{'&'.join(params)}" if params else "/admin/users/")

    # GET handling
    search_query = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "all").strip().upper()
    status_filter_raw = request.GET.get("status", "all").strip().lower()

    if status_filter_raw == "active":
        is_active_filter = True
    elif status_filter_raw == "inactive":
        is_active_filter = False
    else:
        is_active_filter = None

    selected_role = role_filter if role_filter in [r.value for r in RoleEnum] else None

    users = UserService.list_users(
        query=search_query if search_query else None,
        role=selected_role,
        is_active=is_active_filter,
        limit=100
    )

    all_users = UserService.list_users(limit=1000)
    active_count = len([u for u in all_users if u["is_active"]])
    inactive_count = len(all_users) - active_count

    role_counts = {r.value: 0 for r in RoleEnum}
    for u in all_users:
        for r in u["roles"]:
            if r in role_counts:
                role_counts[r] += 1

    context = {
        "users": users,
        "search_query": search_query,
        "role_filter": role_filter,
        "status_filter": status_filter_raw,
        "available_roles": [r.value for r in RoleEnum],
        "stats": {
            "total_users": len(all_users),
            "active_users": active_count,
            "inactive_users": inactive_count,
            "patient_count": role_counts.get("PATIENT", 0),
            "doctor_count": role_counts.get("DOCTOR", 0),
            "receptionist_count": role_counts.get("RECEPTIONIST", 0),
            "admin_count": role_counts.get("ADMIN", 0),
        }
    }
    return render(request, "admin/users.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_doctors_view(request):
    """
    Hospital Administrator Doctor Account & Credential Management View.
    Allows listing, searching, filtering, creating, editing, and toggling doctor profiles.
    Synchronizes status between DoctorProfile and underlying User.
    """
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "create_doctor":
                username = request.POST.get("username", "").strip()
                email = request.POST.get("email", "").strip()
                password = request.POST.get("password", "")
                phone = request.POST.get("phone", "").strip()
                license_number = request.POST.get("license_number", "").strip().upper()

                raw_dept = request.POST.get("department_id")
                department_id = int(raw_dept) if raw_dept and raw_dept.isdigit() else None

                raw_specs = request.POST.getlist("speciality_ids")
                speciality_ids = [int(s) for s in raw_specs if s.isdigit()]

                raw_prim = request.POST.get("primary_speciality_id")
                primary_speciality_id = int(raw_prim) if raw_prim and raw_prim.isdigit() else None

                consultation_fee = float(request.POST.get("consultation_fee", 0.00))
                bio = request.POST.get("bio", "").strip()
                qualifications = request.POST.get("qualifications", "").strip()
                years_of_experience = int(request.POST.get("years_of_experience", 0))
                is_available_for_telehealth = request.POST.get("is_available_for_telehealth") == "on" or request.POST.get("is_available_for_telehealth") == "true" or "is_available_for_telehealth" not in request.POST
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true" or "is_active" not in request.POST

                created = ProfileService.admin_create_doctor(
                    username=username,
                    email=email,
                    password=password,
                    license_number=license_number,
                    department_id=department_id,
                    speciality_ids=speciality_ids,
                    primary_speciality_id=primary_speciality_id,
                    consultation_fee=consultation_fee,
                    bio=bio,
                    qualifications=qualifications,
                    years_of_experience=years_of_experience,
                    is_available_for_telehealth=is_available_for_telehealth,
                    is_active=is_active,
                    phone=phone,
                    assigned_by_id=request.user.id,
                )
                messages.success(request, f"Doctor account Dr. {created['username']} ({created['license_number']}) created successfully.")

            elif action == "edit_doctor":
                doctor_id = int(request.POST.get("doctor_id"))
                email = request.POST.get("email", "").strip() or None
                phone = request.POST.get("phone", "").strip()
                license_number = request.POST.get("license_number", "").strip().upper() or None

                raw_dept = request.POST.get("department_id")
                department_id = int(raw_dept) if raw_dept and raw_dept.isdigit() else None

                raw_specs = request.POST.getlist("speciality_ids")
                speciality_ids = [int(s) for s in raw_specs if s.isdigit()] if raw_specs else None

                raw_prim = request.POST.get("primary_speciality_id")
                primary_speciality_id = int(raw_prim) if raw_prim and raw_prim.isdigit() else None

                raw_fee = request.POST.get("consultation_fee")
                consultation_fee = float(raw_fee) if raw_fee else None

                bio = request.POST.get("bio")
                qualifications = request.POST.get("qualifications")

                raw_exp = request.POST.get("years_of_experience")
                years_of_experience = int(raw_exp) if raw_exp is not None and raw_exp != "" else None

                is_available_for_telehealth = request.POST.get("is_available_for_telehealth") == "on" or request.POST.get("is_available_for_telehealth") == "true"
                is_active = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true"

                updated = ProfileService.admin_update_doctor(
                    doctor_id=doctor_id,
                    email=email,
                    phone=phone,
                    license_number=license_number,
                    department_id=department_id,
                    speciality_ids=speciality_ids,
                    primary_speciality_id=primary_speciality_id,
                    consultation_fee=consultation_fee,
                    bio=bio,
                    qualifications=qualifications,
                    years_of_experience=years_of_experience,
                    is_available_for_telehealth=is_available_for_telehealth,
                    is_active=is_active,
                )
                messages.success(request, f"Doctor Dr. {updated['username']} profile and credentials updated successfully.")

            elif action == "toggle_doctor_status":
                doctor_id = int(request.POST.get("doctor_id"))
                target_status = request.POST.get("target_status", "").lower() == "true"
                updated = ProfileService.toggle_doctor_status(doctor_id, target_status)
                status_str = "activated" if target_status else "deactivated"
                messages.success(request, f"Doctor Dr. {updated['username']} status set to {status_str}.")

            else:
                messages.warning(request, f"Unknown action: '{action}'.")

        except ValueError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Doctor management action failed: {str(e)}")

        q = request.POST.get("current_q", "")
        dept = request.POST.get("current_dept", "")
        spec = request.POST.get("current_spec", "")
        status = request.POST.get("current_status", "")
        params = []
        if q:
            params.append(f"q={q}")
        if dept:
            params.append(f"department_id={dept}")
        if spec:
            params.append(f"speciality_id={spec}")
        if status:
            params.append(f"status={status}")
        return redirect(f"/admin/doctors/?{'&'.join(params)}" if params else "/admin/doctors/")

    # GET handling
    search_query = request.GET.get("q", "").strip()
    raw_dept = request.GET.get("department_id", "").strip()
    selected_dept = int(raw_dept) if raw_dept.isdigit() else None
    raw_spec = request.GET.get("speciality_id", "").strip()
    selected_spec = int(raw_spec) if raw_spec.isdigit() else None
    status_filter_raw = request.GET.get("status", "all").strip().lower()

    if status_filter_raw == "active":
        is_active_filter = True
    elif status_filter_raw == "inactive":
        is_active_filter = False
    else:
        is_active_filter = None

    doctors = ProfileService.admin_list_doctors(
        query=search_query if search_query else None,
        department_id=selected_dept,
        speciality_id=selected_spec,
        is_active=is_active_filter,
        limit=100
    )

    all_doctors = ProfileService.admin_list_doctors(limit=500)
    departments = DepartmentService.list_departments()
    specialities = DepartmentService.list_specialities()

    active_count = len([d for d in all_doctors if d["is_active"]])
    inactive_count = len(all_doctors) - active_count
    telehealth_count = len([d for d in all_doctors if d["is_available_for_telehealth"]])

    context = {
        "doctors": doctors,
        "departments": departments,
        "active_departments": [d for d in departments if d["is_active"]],
        "specialities": specialities,
        "active_specialities": [s for s in specialities if s["is_active"]],
        "search_query": search_query,
        "selected_department": selected_dept or "",
        "selected_speciality": selected_spec or "",
        "status_filter": status_filter_raw,
        "stats": {
            "total_doctors": len(all_doctors),
            "active_doctors": active_count,
            "inactive_doctors": inactive_count,
            "telehealth_doctors": telehealth_count,
            "total_departments": len(departments),
        }
    }
    return render(request, "admin/doctors.html", context)


# =============================================================================
# Phase 5D: Schedule & Holiday Administration Views
# =============================================================================

@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_schedules_view(request):
    """
    Hospital Administrator Doctor Schedules, Breaks, Holidays & Unavailable Periods Hub.
    Allows centralized schedule planning, break coordination, hospital closure declarations,
    and doctor unavailability management with tabbed navigation and capacity KPIs.
    """
    from apps.core.models import WEEKDAY_CHOICES, DoctorProfile

    active_tab = request.GET.get("tab", "schedules").strip().lower()
    if active_tab not in ["schedules", "breaks", "holidays", "unavailability"]:
        active_tab = "schedules"

    if request.method == "POST":
        action = request.POST.get("action")
        redirect_tab = request.POST.get("tab", active_tab)
        current_doctor = request.POST.get("current_doctor", "")
        current_weekday = request.POST.get("current_weekday", "")
        current_status = request.POST.get("current_status", "")

        try:
            # -------------------------------------------------------------
            # Schedules
            # -------------------------------------------------------------
            if action == "create_schedule":
                doctor_id = int(request.POST.get("doctor_id"))
                weekday = int(request.POST.get("weekday"))
                start_parts = request.POST.get("start_time", "").split(":")
                end_parts = request.POST.get("end_time", "").split(":")
                start_t = time(int(start_parts[0]), int(start_parts[1]))
                end_t = time(int(end_parts[0]), int(end_parts[1]))
                duration = int(request.POST.get("slot_duration_minutes", 30))
                eff_from_raw = request.POST.get("effective_from", "").strip()
                eff_until_raw = request.POST.get("effective_until", "").strip()
                eff_from = date.fromisoformat(eff_from_raw) if eff_from_raw else None
                eff_until = date.fromisoformat(eff_until_raw) if eff_until_raw else None
                is_act = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true" or "is_active" not in request.POST

                SchedulingService.create_or_update_schedule(
                    doctor_id=doctor_id,
                    weekday=weekday,
                    start_time=start_t,
                    end_time=end_t,
                    slot_duration_minutes=duration,
                    effective_from=eff_from,
                    effective_until=eff_until,
                    is_active=is_act
                )
                messages.success(request, "Doctor working schedule shift created successfully.")

            elif action == "edit_schedule":
                schedule_id = int(request.POST.get("schedule_id"))
                doctor_id = int(request.POST.get("doctor_id"))
                weekday = int(request.POST.get("weekday"))
                start_parts = request.POST.get("start_time", "").split(":")
                end_parts = request.POST.get("end_time", "").split(":")
                start_t = time(int(start_parts[0]), int(start_parts[1]))
                end_t = time(int(end_parts[0]), int(end_parts[1]))
                duration = int(request.POST.get("slot_duration_minutes", 30))
                eff_from_raw = request.POST.get("effective_from", "").strip()
                eff_until_raw = request.POST.get("effective_until", "").strip()
                eff_from = date.fromisoformat(eff_from_raw) if eff_from_raw else None
                eff_until = date.fromisoformat(eff_until_raw) if eff_until_raw else None
                is_act = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true"

                SchedulingService.create_or_update_schedule(
                    doctor_id=doctor_id,
                    weekday=weekday,
                    start_time=start_t,
                    end_time=end_t,
                    slot_duration_minutes=duration,
                    effective_from=eff_from,
                    effective_until=eff_until,
                    schedule_id=schedule_id,
                    is_active=is_act
                )
                messages.success(request, "Working schedule updated successfully.")

            elif action == "toggle_schedule_status":
                schedule_id = int(request.POST.get("schedule_id"))
                target_status = request.POST.get("target_status", "").lower() == "true"
                SchedulingService.toggle_schedule_status(schedule_id, target_status)
                status_str = "activated" if target_status else "deactivated"
                messages.success(request, f"Schedule shift {status_str} successfully.")

            elif action == "delete_schedule":
                schedule_id = int(request.POST.get("schedule_id"))
                SchedulingService.delete_schedule(schedule_id)
                messages.success(request, "Working schedule shift deleted successfully.")

            # -------------------------------------------------------------
            # Breaks
            # -------------------------------------------------------------
            elif action == "create_break":
                doctor_id = int(request.POST.get("doctor_id"))
                raw_weekday = request.POST.get("weekday", "").strip()
                weekday = int(raw_weekday) if raw_weekday.isdigit() else None
                start_parts = request.POST.get("start_time", "").split(":")
                end_parts = request.POST.get("end_time", "").split(":")
                start_t = time(int(start_parts[0]), int(start_parts[1]))
                end_t = time(int(end_parts[0]), int(end_parts[1]))
                desc = request.POST.get("description", "Lunch Break").strip()
                eff_from_raw = request.POST.get("effective_from", "").strip()
                eff_until_raw = request.POST.get("effective_until", "").strip()
                eff_from = date.fromisoformat(eff_from_raw) if eff_from_raw else None
                eff_until = date.fromisoformat(eff_until_raw) if eff_until_raw else None

                SchedulingService.create_or_update_break(
                    doctor_id=doctor_id,
                    start_time=start_t,
                    end_time=end_t,
                    description=desc,
                    weekday=weekday,
                    effective_from=eff_from,
                    effective_until=eff_until
                )
                messages.success(request, "Doctor break scheduled successfully.")

            elif action == "edit_break":
                break_id = int(request.POST.get("break_id"))
                doctor_id = int(request.POST.get("doctor_id"))
                raw_weekday = request.POST.get("weekday", "").strip()
                weekday = int(raw_weekday) if raw_weekday.isdigit() else None
                start_parts = request.POST.get("start_time", "").split(":")
                end_parts = request.POST.get("end_time", "").split(":")
                start_t = time(int(start_parts[0]), int(start_parts[1]))
                end_t = time(int(end_parts[0]), int(end_parts[1]))
                desc = request.POST.get("description", "Lunch Break").strip()
                eff_from_raw = request.POST.get("effective_from", "").strip()
                eff_until_raw = request.POST.get("effective_until", "").strip()
                eff_from = date.fromisoformat(eff_from_raw) if eff_from_raw else None
                eff_until = date.fromisoformat(eff_until_raw) if eff_until_raw else None
                is_act = request.POST.get("is_active") == "on" or request.POST.get("is_active") == "true"

                SchedulingService.create_or_update_break(
                    doctor_id=doctor_id,
                    start_time=start_t,
                    end_time=end_t,
                    description=desc,
                    weekday=weekday,
                    effective_from=eff_from,
                    effective_until=eff_until,
                    break_id=break_id,
                    is_active=is_act
                )
                messages.success(request, "Doctor break updated successfully.")

            elif action == "toggle_break_status":
                break_id = int(request.POST.get("break_id"))
                target_status = request.POST.get("target_status", "").lower() == "true"
                SchedulingService.toggle_break_status(break_id, target_status)
                status_str = "activated" if target_status else "deactivated"
                messages.success(request, f"Doctor break {status_str} successfully.")

            elif action == "delete_break":
                break_id = int(request.POST.get("break_id"))
                SchedulingService.delete_break(break_id)
                messages.success(request, "Doctor break deleted successfully.")

            # -------------------------------------------------------------
            # Holidays
            # -------------------------------------------------------------
            elif action == "create_holiday":
                raw_doc = request.POST.get("doctor_id", "").strip()
                doctor_id = int(raw_doc) if raw_doc.isdigit() else None
                h_date_raw = request.POST.get("holiday_date", "").strip()
                h_date = date.fromisoformat(h_date_raw)
                desc = request.POST.get("description", "").strip()

                result = SchedulingService.create_hospital_holiday(
                    holiday_date=h_date,
                    description=desc,
                    doctor_id=doctor_id
                )
                if result.get("hospital_wide"):
                    messages.success(
                        request,
                        f"Hospital-wide holiday for {result['holiday_date']} declared ({result['created_count']} doctor records registered)."
                    )
                else:
                    messages.success(request, f"Holiday on {result['holiday_date']} scheduled for doctor.")

            elif action == "delete_holiday":
                holiday_id = int(request.POST.get("holiday_id"))
                SchedulingService.delete_holiday_by_id(holiday_id)
                messages.success(request, "Holiday record removed successfully.")

            # -------------------------------------------------------------
            # Unavailable Periods
            # -------------------------------------------------------------
            elif action == "create_unavailable_period":
                doctor_id = int(request.POST.get("doctor_id"))
                st_raw = request.POST.get("start_datetime", "").strip()
                et_raw = request.POST.get("end_datetime", "").strip()
                st_dt = datetime.fromisoformat(st_raw)
                et_dt = datetime.fromisoformat(et_raw)
                reason = request.POST.get("reason", "").strip()

                SchedulingService.create_unavailable_period(
                    doctor_id=doctor_id,
                    start_datetime=st_dt,
                    end_datetime=et_dt,
                    reason=reason,
                    user_id=request.user.id
                )
                messages.success(request, "Doctor unavailable period created successfully.")

            elif action == "edit_unavailable_period":
                period_id = int(request.POST.get("period_id"))
                st_raw = request.POST.get("start_datetime", "").strip()
                et_raw = request.POST.get("end_datetime", "").strip()
                st_dt = datetime.fromisoformat(st_raw)
                et_dt = datetime.fromisoformat(et_raw)
                reason = request.POST.get("reason", "").strip()

                SchedulingService.update_unavailable_period(
                    period_id=period_id,
                    start_datetime=st_dt,
                    end_datetime=et_dt,
                    reason=reason
                )
                messages.success(request, "Doctor unavailable period updated successfully.")

            elif action == "delete_unavailable_period":
                period_id = int(request.POST.get("period_id"))
                SchedulingService.delete_unavailable_period(period_id)
                messages.success(request, "Doctor unavailable period removed successfully.")

            else:
                messages.warning(request, f"Unknown action: '{action}'.")

        except ValueError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Operation failed: {str(e)}")

        redirect_url = f"/admin/schedules/?tab={redirect_tab}"
        if current_doctor:
            redirect_url += f"&doctor_id={current_doctor}"
        if current_weekday:
            redirect_url += f"&weekday={current_weekday}"
        if current_status:
            redirect_url += f"&status={current_status}"
        return redirect(redirect_url)

    # GET handling
    raw_doc = request.GET.get("doctor_id", "").strip()
    selected_doc = int(raw_doc) if raw_doc.isdigit() else None
    raw_weekday = request.GET.get("weekday", "").strip()
    selected_weekday = int(raw_weekday) if raw_weekday.isdigit() else None
    status_filter_raw = request.GET.get("status", "all").strip().lower()

    if status_filter_raw == "active":
        is_active_filter = True
    elif status_filter_raw == "inactive":
        is_active_filter = False
    else:
        is_active_filter = None

    schedules = SchedulingService.admin_list_schedules(
        doctor_id=selected_doc,
        weekday=selected_weekday,
        is_active=is_active_filter
    )
    breaks = SchedulingService.admin_list_breaks(
        doctor_id=selected_doc,
        weekday=selected_weekday,
        is_active=is_active_filter
    )
    holidays = SchedulingService.admin_list_holidays(
        doctor_id=selected_doc,
        upcoming_only=False
    )
    unavailable_periods = SchedulingService.admin_list_unavailable_periods(
        doctor_id=selected_doc,
        upcoming_only=False
    )

    doctors = DoctorProfile.objects.select_related("user", "department").filter(is_active=True).order_by("user__username")
    kpi = SchedulingService.get_schedule_kpi_summary()

    context = {
        "active_tab": active_tab,
        "selected_doctor": selected_doc or "",
        "selected_weekday": selected_weekday if selected_weekday is not None else "",
        "status_filter": status_filter_raw,
        "schedules": schedules,
        "breaks": breaks,
        "holidays": holidays,
        "unavailable_periods": unavailable_periods,
        "doctors": doctors,
        "weekday_choices": WEEKDAY_CHOICES,
        "kpi": kpi,
    }
    return render(request, "admin/schedules.html", context)



# -----------------------------------------------------------------------------
# Doctor Scheduling Views (Phase 3)
# -----------------------------------------------------------------------------
@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_schedule_view(request):
    """Manage weekly shifts, breaks, and holidays for the authenticated doctor."""
    profile = ProfileService.get_or_create_doctor_profile(request.user.id)
    doc_id = profile["id"]

    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "add_schedule":
                weekday = int(request.POST.get("weekday"))
                st_parts = request.POST.get("start_time").split(":")
                et_parts = request.POST.get("end_time").split(":")
                duration = int(request.POST.get("slot_duration_minutes", 30))
                SchedulingService.create_or_update_schedule(
                    doctor_id=doc_id,
                    weekday=weekday,
                    start_time=time(int(st_parts[0]), int(st_parts[1])),
                    end_time=time(int(et_parts[0]), int(et_parts[1])),
                    slot_duration_minutes=duration
                )
                messages.success(request, "Working shift added successfully.")
            elif action == "delete_schedule":
                sched_id = int(request.POST.get("schedule_id"))
                SchedulingService.delete_schedule(sched_id, doc_id)
                messages.success(request, "Working shift removed.")
            elif action == "add_break":
                st_parts = request.POST.get("start_time").split(":")
                et_parts = request.POST.get("end_time").split(":")
                desc = request.POST.get("description", "Break")
                raw_w = request.POST.get("weekday")
                w_day = int(raw_w) if raw_w and raw_w.isdigit() else None
                SchedulingService.create_or_update_break(
                    doctor_id=doc_id,
                    start_time=time(int(st_parts[0]), int(st_parts[1])),
                    end_time=time(int(et_parts[0]), int(et_parts[1])),
                    description=desc,
                    weekday=w_day
                )
                messages.success(request, "Break period scheduled.")
            elif action == "delete_break":
                b_id = int(request.POST.get("break_id"))
                SchedulingService.delete_break(b_id, doc_id)
                messages.success(request, "Break removed.")
            elif action == "add_holiday":
                h_str = request.POST.get("holiday_date")
                desc = request.POST.get("description", "Day Off")
                h_date = datetime.strptime(h_str, "%Y-%m-%d").date()
                SchedulingService.create_holiday(doc_id, h_date, desc)
                messages.success(request, f"Holiday on {h_date} registered.")
            elif action == "delete_holiday":
                h_id = int(request.POST.get("holiday_id"))
                SchedulingService.delete_holiday(h_id, doc_id)
                messages.success(request, "Holiday removed.")
        except Exception as e:
            messages.error(request, f"Schedule update error: {str(e)}")

        return redirect("/doctor/schedule/")

    schedules = SchedulingService.get_doctor_schedules(doc_id)
    breaks = SchedulingService.get_doctor_breaks(doc_id)
    holidays = SchedulingService.get_doctor_holidays(doc_id)

    context = {
        "schedules": schedules,
        "breaks": breaks,
        "holidays": holidays,
    }
    return render(request, "doctor/schedule.html", context)


# -----------------------------------------------------------------------------
# Appointments Views (Phase 3)
# -----------------------------------------------------------------------------
@login_required
@role_required(RoleEnum.PATIENT.value)
def patient_appointments_view(request):
    """View upcoming and past appointments for authenticated patient."""
    all_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names
    )
    today_str = (timezone.localdate() if hasattr(timezone, "localdate") else date.today()).isoformat()

    upcoming = [a for a in all_apts if a["appointment_date"] >= today_str and a["status"] in ["CONFIRMED", "PENDING"]]
    past = [a for a in all_apts if a not in upcoming]

    context = {
        "upcoming_appointments": upcoming,
        "past_appointments": past,
    }
    return render(request, "patient/appointments.html", context)


@login_required
def patient_book_appointment_view(request):
    """Patient or Receptionist appointment booking workflow."""
    # Enforce role: Patient or Receptionist or Admin
    roles = request.user.role_names
    if not has_role(roles, [RoleEnum.PATIENT.value, RoleEnum.RECEPTIONIST.value, RoleEnum.ADMIN.value]):
        messages.error(request, "Access Denied: You cannot book appointments.")
        return redirect("/")

    today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
    tomorrow = today + timedelta(days=1)

    selected_doc_id = request.GET.get("doctor_id") or request.POST.get("doctor_id")
    selected_date_str = request.GET.get("date") or request.POST.get("appointment_date") or tomorrow.isoformat()

    try:
        parsed_date = datetime.strptime(selected_date_str, "%Y-%m-%d").date()
    except Exception:
        parsed_date = tomorrow

    selected_doctor = None
    available_slots = []
    if selected_doc_id and selected_doc_id.isdigit():
        doc_id_int = int(selected_doc_id)
        selected_doctor = ProfileService.get_doctor_profile_by_id(doc_id_int)
        if selected_doctor:
            available_slots = SchedulingService.generate_available_slots(doc_id_int, parsed_date)

    if request.method == "POST":
        slot_str = request.POST.get("slot")
        apt_type = request.POST.get("appointment_type", "IN_PERSON")
        reason = request.POST.get("reason_for_visit", "")

        if not slot_str or "-" not in slot_str:
            messages.error(request, "Please select an available time slot.")
            return redirect(f"/patient/appointments/book/?doctor_id={selected_doc_id}&date={parsed_date.isoformat()}")

        parts = slot_str.split("-")
        st_parts = parts[0].split(":")
        et_parts = parts[1].split(":")

        start_t = time(int(st_parts[0]), int(st_parts[1]))
        end_t = time(int(et_parts[0]), int(et_parts[1]))

        # Determine patient_id
        if RoleEnum.PATIENT.value in roles:
            patient_profile = ProfileService.get_or_create_patient_profile(request.user.id)
            target_patient_id = patient_profile["id"]
        else:
            # Receptionist booking: default to patient_john if unspecified for demo flow
            from apps.core.models import PatientProfile
            p = PatientProfile.objects.first()
            target_patient_id = p.id if p else 1

        try:
            AppointmentService.book_appointment(
                patient_id=target_patient_id,
                doctor_id=int(selected_doc_id),
                appointment_date=parsed_date,
                start_time=start_t,
                end_time=end_t,
                appointment_type=apt_type,
                reason_for_visit=reason,
                created_by_user_id=request.user.id
            )
            messages.success(request, f"Appointment confirmed with {selected_doctor['username']} on {parsed_date} at {start_t.strftime('%H:%M')}.")
            if RoleEnum.RECEPTIONIST.value in roles:
                return redirect("/receptionist/appointments/")
            return redirect("/patient/appointments/")
        except AppointmentConflictError as e:
            messages.error(request, f"Booking Conflict: {str(e)}")
        except Exception as e:
            messages.error(request, f"Booking failed: {str(e)}")

        return redirect(f"/patient/appointments/book/?doctor_id={selected_doc_id}&date={parsed_date.isoformat()}")

    doctors = ProfileService.search_doctors()

    context = {
        "doctors": doctors,
        "selected_doctor": selected_doctor,
        "selected_doctor_id": int(selected_doc_id) if selected_doc_id and selected_doc_id.isdigit() else None,
        "selected_date": parsed_date.isoformat(),
        "min_date": today.isoformat(),
        "available_slots": available_slots,
    }
    return render(request, "patient/book_appointment.html", context)


@login_required
@role_required(RoleEnum.PATIENT.value)
def patient_appointments_manage_view(request):
    """Handle patient appointment cancellations."""
    if request.method == "POST":
        action = request.POST.get("action")
        apt_id = int(request.POST.get("appointment_id"))
        reason = request.POST.get("reason", "Cancelled by patient")

        if action == "cancel":
            try:
                AppointmentService.cancel_appointment(
                    appointment_id=apt_id,
                    reason=reason,
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names
                )
                messages.success(request, "Appointment has been cancelled and the slot has been released.")
            except Exception as e:
                messages.error(request, f"Cancellation failed: {str(e)}")

    return redirect("/patient/appointments/")


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
def receptionist_appointments_view(request):
    """Daily front-desk appointments and roster."""
    today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
    date_str = request.GET.get("date") or today.isoformat()
    doc_id = request.GET.get("doctor_id")
    status_filter = request.GET.get("status")

    try:
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except Exception:
        parsed_date = today

    parsed_doc = int(doc_id) if doc_id and doc_id.isdigit() else None

    apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        doctor_id=parsed_doc,
        target_date=parsed_date,
        status=status_filter if status_filter else None
    )

    doctors = ProfileService.search_doctors()

    context = {
        "appointments": apts,
        "doctors": doctors,
        "selected_date": parsed_date.isoformat(),
        "selected_doctor_id": doc_id or "",
        "selected_status": status_filter or "",
    }
    return render(request, "receptionist/appointments.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
def receptionist_appointments_manage_view(request):
    """Front-desk action handler for cancelling or checking in appointments."""
    if request.method == "POST":
        action = request.POST.get("action")
        apt_id = int(request.POST.get("appointment_id"))
        reason = request.POST.get("reason", "Front-desk update")

        if action == "cancel":
            try:
                AppointmentService.cancel_appointment(
                    appointment_id=apt_id,
                    reason=reason,
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names
                )
                messages.success(request, f"Appointment #{apt_id} cancelled.")
            except Exception as e:
                messages.error(request, f"Operation failed: {str(e)}")
        elif action == "confirm":
            try:
                AppointmentService.admin_update_status(
                    appointment_id=apt_id,
                    new_status="CONFIRMED",
                    reason="Confirmed by front desk receptionist",
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    ip_address=_get_client_ip(request)
                )
                messages.success(request, f"Appointment #{apt_id} confirmed.")
            except Exception as e:
                messages.error(request, f"Operation failed: {str(e)}")

    return redirect("/receptionist/appointments/")


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_appointments_view(request):
    """
    Hospital Administrator Central Appointment Oversight Hub.
    Provides multi-criteria search, filtering, pagination, live KPI statistics,
    and administrative operations (reschedule, cancel, confirm, no-show).
    """
    from datetime import datetime, time

    if request.method == "POST":
        action = request.POST.get("action")
        apt_id_str = request.POST.get("appointment_id", "")
        apt_id = int(apt_id_str) if apt_id_str.isdigit() else 0
        client_ip = _get_client_ip(request)

        try:
            if action == "confirm":
                AppointmentService.admin_update_status(
                    appointment_id=apt_id,
                    new_status="CONFIRMED",
                    reason="Confirmed by hospital administrator",
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    ip_address=client_ip
                )
                messages.success(request, f"Appointment #{apt_id} confirmed successfully.")

            elif action == "cancel":
                reason = request.POST.get("reason", "").strip()
                if not reason:
                    messages.error(request, "A cancellation reason is required.")
                else:
                    AppointmentService.cancel_appointment(
                        appointment_id=apt_id,
                        reason=reason,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names
                    )
                    messages.success(request, f"Appointment #{apt_id} has been cancelled and the slot released.")

            elif action == "no_show":
                AppointmentService.admin_update_status(
                    appointment_id=apt_id,
                    new_status="NO_SHOW",
                    reason=request.POST.get("reason", "Patient did not attend"),
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    ip_address=client_ip
                )
                messages.success(request, f"Appointment #{apt_id} marked as NO-SHOW.")

            elif action == "reschedule":
                new_date_str = request.POST.get("new_date", "").strip()
                new_start_time_str = request.POST.get("new_start_time", "").strip()
                new_end_time_str = request.POST.get("new_end_time", "").strip()
                new_doc_id_str = request.POST.get("new_doctor_id", "").strip()
                new_doc_id = int(new_doc_id_str) if new_doc_id_str.isdigit() else None

                if not (new_date_str and new_start_time_str and new_end_time_str):
                    messages.error(request, "New date, start time, and end time are required.")
                else:
                    new_date = datetime.strptime(new_date_str, "%Y-%m-%d").date()
                    s_parts = [int(p) for p in new_start_time_str.split(":")]
                    e_parts = [int(p) for p in new_end_time_str.split(":")]
                    new_start_t = time(s_parts[0], s_parts[1])
                    new_end_t = time(e_parts[0], e_parts[1])

                    AppointmentService.reschedule_appointment(
                        appointment_id=apt_id,
                        new_date=new_date,
                        new_start_time=new_start_t,
                        new_end_time=new_end_t,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        new_doctor_id=new_doc_id
                    )
                    messages.success(request, f"Appointment #{apt_id} rescheduled to {new_date_str} {new_start_time_str}-{new_end_time_str}.")

            else:
                messages.error(request, f"Unknown action '{action}'.")

        except AppointmentConflictError as e:
            messages.error(request, f"Scheduling Conflict: {str(e)}")
        except Exception as e:
            messages.error(request, f"Operation failed: {str(e)}")

        query_string = request.GET.urlencode()
        redirect_url = f"/admin/appointments/?{query_string}" if query_string else "/admin/appointments/"
        return redirect(redirect_url)

    # GET Request: Parse filters, search query, date ranges, and pagination
    q = request.GET.get("q", "").strip()
    dept_id = request.GET.get("department_id", "").strip()
    doc_id = request.GET.get("doctor_id", "").strip()
    status_filter = request.GET.get("status", "").strip()
    apt_type = request.GET.get("type", "").strip()
    date_preset = request.GET.get("preset", "").strip()
    date_from_str = request.GET.get("date_from", "").strip()
    date_to_str = request.GET.get("date_to", "").strip()
    page_str = request.GET.get("page", "1").strip()

    date_from = None
    if date_from_str:
        try:
            date_from = datetime.strptime(date_from_str, "%Y-%m-%d").date()
        except Exception:
            pass

    date_to = None
    if date_to_str:
        try:
            date_to = datetime.strptime(date_to_str, "%Y-%m-%d").date()
        except Exception:
            pass

    page = int(page_str) if page_str.isdigit() and int(page_str) > 0 else 1

    res = AppointmentService.admin_list_appointments(
        search_query=q or None,
        department_id=int(dept_id) if dept_id.isdigit() else None,
        doctor_id=int(doc_id) if doc_id.isdigit() else None,
        status=status_filter or None,
        appointment_type=apt_type or None,
        date_from=date_from,
        date_to=date_to,
        date_preset=date_preset or None,
        page=page,
        page_size=20
    )

    departments = DepartmentService.list_departments()
    doctors = ProfileService.search_doctors()
    kpis = AppointmentService.get_appointment_kpi_summary()

    get_params = request.GET.copy()
    if "page" in get_params:
        del get_params["page"]
    base_query_string = get_params.urlencode()

    today_str = (timezone.localdate() if hasattr(timezone, "localdate") else date.today()).isoformat()

    context = {
        "appointments": res["items"],
        "total": res["total"],
        "page": res["page"],
        "page_size": res["page_size"],
        "total_pages": res["total_pages"],
        "departments": departments,
        "doctors": doctors,
        "kpis": kpis,
        "q": q,
        "selected_department_id": dept_id,
        "selected_doctor_id": doc_id,
        "selected_status": status_filter,
        "selected_type": apt_type,
        "selected_preset": date_preset,
        "date_from": date_from_str,
        "date_to": date_to_str,
        "base_query_string": base_query_string,
        "today_str": today_str,
    }
    return render(request, "admin/appointments.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_appointment_detail_json_view(request, appointment_id: int):
    """Returns appointment detail JSON for client-side modal inspection."""
    from django.http import JsonResponse
    detail = AppointmentService.admin_get_appointment_detail(appointment_id)
    if not detail:
        return JsonResponse({"error": "Appointment not found."}, status=404)
    return JsonResponse(detail)


# -----------------------------------------------------------------------------
# Phase 4 Step 4A: Doctor Consultation Workspace Views & Helpers
# -----------------------------------------------------------------------------

def _get_client_ip(request):
    """Extracts client IP address safely from request headers or remote address."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def _extract_prescription_items_from_post(request):
    """Parses medication items submitted from the prescription drafting table."""
    med_names = request.POST.getlist("medication_name[]") or request.POST.getlist("medication_name")
    generic_names = request.POST.getlist("generic_name[]") or request.POST.getlist("generic_name")
    strengths = request.POST.getlist("strength[]") or request.POST.getlist("strength")
    dosages = request.POST.getlist("dosage[]") or request.POST.getlist("dosage")
    routes = request.POST.getlist("route[]") or request.POST.getlist("route")
    frequencies = request.POST.getlist("frequency[]") or request.POST.getlist("frequency")
    durations = request.POST.getlist("duration[]") or request.POST.getlist("duration")
    quantities = request.POST.getlist("quantity[]") or request.POST.getlist("quantity")
    instructions = request.POST.getlist("instructions[]") or request.POST.getlist("instructions")

    items = []
    for i, name in enumerate(med_names):
        name_clean = name.strip()
        if not name_clean:
            continue
        gen_clean = generic_names[i].strip() if i < len(generic_names) else ""
        instr_clean = instructions[i].strip() if i < len(instructions) else ""
        if gen_clean and gen_clean.lower() != name_clean.lower() and f"Generic: {gen_clean}" not in instr_clean:
            instr_clean = f"[Generic: {gen_clean}] {instr_clean}".strip()

        strength_clean = strengths[i].strip() if i < len(strengths) else ""
        dosage_clean = dosages[i].strip() if i < len(dosages) else ""
        # Clinical safety: Do NOT silently assume strength is dosage or fallback to '1 dose'.
        # Prescription dosage must be explicitly entered or confirmed by the physician.

        route_clean = routes[i].strip() if i < len(routes) else "Oral"
        if not route_clean:
            route_clean = "Oral"

        freq_clean = frequencies[i].strip() if i < len(frequencies) else ""
        dur_clean = durations[i].strip() if i < len(durations) else ""
        qty_clean = quantities[i].strip() if i < len(quantities) else ""

        items.append({
            "medication_name": name_clean,
            "strength": strength_clean,
            "dosage": dosage_clean,
            "route": route_clean,
            "frequency": freq_clean,
            "duration": dur_clean,
            "quantity": qty_clean,
            "instructions": instr_clean,
        })
    return items


@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_consultation_workspace_view(request, appointment_id):
    """
    Doctor Consultation Workspace.
    Enforces server-side assigned-doctor access, prevents IDOR, and provides full lifecycle:
    - Review patient demographics, history, and appointment details
    - Start clinical consultation encounter (idempotent)
    - Document clinical findings (chief complaint, exam findings, diagnosis, treatment plan)
    - Electronic prescription drafting (dynamic items add/remove, dosage, route, frequency)
    - Save drafts, issue prescriptions, and finalize/complete consultations
    - Append non-destructive amendments to completed consultations
    """
    from apps.core.models import Appointment, Consultation, Prescription, ConsultationAmendment

    client_ip = _get_client_ip(request)

    # 1. Fetch appointment with patient & doctor relations
    apt = (
        Appointment.objects.select_related(
            "patient__user", "patient", "doctor__user", "doctor__department", "consultation"
        )
        .filter(id=appointment_id)
        .first()
    )
    if not apt:
        messages.error(request, f"Appointment #{appointment_id} does not exist.")
        return redirect("/doctor/dashboard/")

    # 2. Strict IDOR & Object-Level Doctor Authorization check
    if apt.doctor.user_id != request.user.id:
        ClinicalAuditService.log_clinical_event(
            action="CONSULTATION_WORKSPACE_ACCESS",
            resource_type="Appointment",
            resource_id=str(appointment_id),
            actor_id=request.user.id,
            actor_role=RoleEnum.DOCTOR.value,
            patient_id=apt.patient_id,
            ip_address=client_ip,
            outcome="DENIED",
            metadata={"reason": "Doctor attempted to access an appointment assigned to another physician."}
        )
        raise PermissionDenied("Access Denied: You are not the assigned physician for this appointment.")

    # 3. Check for cancelled appointment
    if apt.status == "CANCELLED":
        messages.error(request, "This appointment has been cancelled. Consultations cannot be conducted.")
        return redirect("/doctor/dashboard/")

    # Retrieve existing consultation if started
    consultation = None
    try:
        consultation = apt.consultation
    except Exception:
        consultation = Consultation.objects.filter(appointment_id=apt.id).first()

    # 4. Handle POST actions
    if request.method == "POST":
        action = request.POST.get("action", "").strip()

        # Action: START CONSULTATION
        if action == "start":
            try:
                ConsultationService.start_consultation(
                    appointment_id=apt.id,
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    ip_address=client_ip
                )
                messages.success(request, "Clinical consultation encounter initiated successfully.")
            except Exception as e:
                messages.error(request, f"Could not start consultation: {str(e)}")
            return redirect(f"/doctor/consultation/{appointment_id}/")

        # Action: SAVE DRAFT (Consultation Notes + optional Prescription Draft)
        elif action in ("save_draft", "save_consultation_draft"):
            if not consultation:
                messages.error(request, "Please start the consultation encounter before saving clinical notes.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            if consultation.status == "COMPLETED":
                messages.error(request, "Cannot modify a completed consultation. Use clinical amendments.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            doc_form = ConsultationDocumentationForm(request.POST)
            if doc_form.is_valid():
                chief_complaint = doc_form.cleaned_data.get("chief_complaint", "")
                examination_notes = doc_form.cleaned_data.get("examination_notes", "")
                diagnosis = doc_form.cleaned_data.get("diagnosis", "")
                treatment_plan = doc_form.cleaned_data.get("treatment_plan", "")

                try:
                    ConsultationService.save_consultation_draft(
                        consultation_id=consultation.id,
                        chief_complaint=chief_complaint,
                        examination_notes=examination_notes,
                        diagnosis=diagnosis,
                        treatment_plan=treatment_plan,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        ip_address=client_ip
                    )

                    # Also save draft prescription if items were provided and no prescription is already issued
                    med_names = request.POST.getlist("medication_name[]") or request.POST.getlist("medication_name")
                    if any(m.strip() for m in med_names) and not consultation.prescriptions.filter(status="ISSUED").exists():
                        rx_items = _extract_prescription_items_from_post(request)
                        rx_notes = request.POST.get("clinical_notes", "").strip()
                        existing_rx = consultation.prescriptions.filter(status="DRAFT").first()
                        if existing_rx:
                            PrescriptionService.update_prescription_draft(
                                prescription_id=existing_rx.id,
                                clinical_notes=rx_notes,
                                items=rx_items,
                                requesting_user_id=request.user.id,
                                user_roles=request.user.role_names,
                                ip_address=client_ip
                            )
                        else:
                            PrescriptionService.create_prescription_draft(
                                consultation_id=consultation.id,
                                clinical_notes=rx_notes,
                                items=rx_items,
                                requesting_user_id=request.user.id,
                                user_roles=request.user.role_names,
                                ip_address=client_ip
                            )
                        messages.success(request, "Consultation draft and prescription items saved successfully.")
                    else:
                        messages.success(request, "Consultation documentation draft saved successfully.")
                except Exception as e:
                    messages.error(request, f"Error saving draft: {str(e)}")
            else:
                messages.error(request, "Form validation failed. Please review the entered clinical data.")
            return redirect(f"/doctor/consultation/{appointment_id}/")

        # Action: COMPLETE CONSULTATION
        elif action == "complete_consultation":
            if not consultation:
                messages.error(request, "Consultation has not been started.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            if consultation.status == "COMPLETED":
                messages.info(request, "This consultation is already completed.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            # First save any pending form changes
            doc_form = ConsultationDocumentationForm(request.POST)
            if doc_form.is_valid():
                try:
                    ConsultationService.save_consultation_draft(
                        consultation_id=consultation.id,
                        chief_complaint=doc_form.cleaned_data.get("chief_complaint", ""),
                        examination_notes=doc_form.cleaned_data.get("examination_notes", ""),
                        diagnosis=doc_form.cleaned_data.get("diagnosis", ""),
                        treatment_plan=doc_form.cleaned_data.get("treatment_plan", ""),
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        ip_address=client_ip
                    )
                    ConsultationService.complete_consultation(
                        consultation_id=consultation.id,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        ip_address=client_ip
                    )
                    messages.success(request, "Consultation successfully completed and locked. Documentation is now immutable.")
                except Exception as e:
                    messages.error(request, f"Error completing consultation: {str(e)}")
            else:
                messages.error(request, "Please fix form errors before completing the consultation.")
            return redirect(f"/doctor/consultation/{appointment_id}/")

        # Action: SAVE PRESCRIPTION DRAFT
        elif action == "save_prescription_draft":
            if not consultation:
                messages.error(request, "Please start consultation before prescribing.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            # Duplicate Prevention: Block new drafts if prescription already issued
            if consultation.prescriptions.filter(status="ISSUED").exists():
                messages.info(
                    request,
                    "An official prescription has already been issued and locked for this encounter. "
                    "To modify treatment, cancel the existing prescription with a clinical reason first."
                )
                return redirect(f"/doctor/consultation/{appointment_id}/")

            rx_items = _extract_prescription_items_from_post(request)
            rx_notes = request.POST.get("clinical_notes", "").strip()

            if not rx_items:
                messages.error(request, "Prescription must contain at least one valid medication item.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            try:
                existing_rx = consultation.prescriptions.filter(status="DRAFT").first()
                if existing_rx:
                    PrescriptionService.update_prescription_draft(
                        prescription_id=existing_rx.id,
                        clinical_notes=rx_notes,
                        items=rx_items,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        ip_address=client_ip
                    )
                    messages.success(request, f"Prescription draft #{existing_rx.prescription_number} updated.")
                else:
                    new_rx = PrescriptionService.create_prescription_draft(
                        consultation_id=consultation.id,
                        clinical_notes=rx_notes,
                        items=rx_items,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        ip_address=client_ip
                    )
                    messages.success(request, f"Prescription draft #{new_rx['prescription_number']} created.")
            except Exception as e:
                messages.error(request, f"Could not save prescription draft: {str(e)}")
            return redirect(f"/doctor/consultation/{appointment_id}/")

        # Action: ISSUE PRESCRIPTION
        elif action == "issue_prescription":
            if not consultation:
                messages.error(request, "Consultation must be active to issue a prescription.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            # Duplicate Submission / Idempotency Prevention
            already_issued = consultation.prescriptions.filter(status="ISSUED").first()
            if already_issued:
                messages.info(
                    request,
                    f"Prescription #{already_issued.prescription_number} has already been issued for this consultation encounter. "
                    "Duplicate submission prevented."
                )
                return redirect(f"/doctor/consultation/{appointment_id}/")

            rx_id = request.POST.get("prescription_id")
            rx_obj = None
            if rx_id and rx_id.isdigit():
                rx_obj = consultation.prescriptions.filter(id=int(rx_id), status="DRAFT").first()

            rx_items = _extract_prescription_items_from_post(request)
            rx_notes = request.POST.get("clinical_notes", "").strip()

            try:
                if not rx_obj and not rx_items:
                    messages.error(request, "No medication items specified to issue.")
                    return redirect(f"/doctor/consultation/{appointment_id}/")

                if rx_items:
                    existing_rx = rx_obj or consultation.prescriptions.filter(status="DRAFT").first()
                    if existing_rx:
                        PrescriptionService.update_prescription_draft(
                            prescription_id=existing_rx.id,
                            clinical_notes=rx_notes,
                            items=rx_items,
                            requesting_user_id=request.user.id,
                            user_roles=request.user.role_names,
                            ip_address=client_ip
                        )
                        rx_id_to_issue = existing_rx.id
                    else:
                        new_rx = PrescriptionService.create_prescription_draft(
                            consultation_id=consultation.id,
                            clinical_notes=rx_notes,
                            items=rx_items,
                            requesting_user_id=request.user.id,
                            user_roles=request.user.role_names,
                            ip_address=client_ip
                        )
                        rx_id_to_issue = new_rx["id"]
                else:
                    rx_id_to_issue = rx_obj.id

                issued = PrescriptionService.issue_prescription(
                    prescription_id=rx_id_to_issue,
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    ip_address=client_ip
                )
                messages.success(request, f"Official prescription #{issued['prescription_number']} issued and finalized.")
            except Exception as e:
                messages.error(request, f"Failed to issue prescription: {str(e)}")
            return redirect(f"/doctor/consultation/{appointment_id}/")

        # Action: CANCEL PRESCRIPTION
        elif action == "cancel_prescription":
            rx_id = request.POST.get("prescription_id")
            reason = request.POST.get("cancel_reason", "Clinical adjustment")
            if not rx_id or not rx_id.isdigit():
                messages.error(request, "Prescription ID required for cancellation.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            try:
                res = PrescriptionService.cancel_prescription(
                    prescription_id=int(rx_id),
                    reason=reason,
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    ip_address=client_ip
                )
                messages.success(request, f"Prescription #{res['prescription_number']} has been cancelled.")
            except Exception as e:
                messages.error(request, f"Could not cancel prescription: {str(e)}")
            return redirect(f"/doctor/consultation/{appointment_id}/")

        # Action: ADD AMENDMENT
        elif action == "add_amendment":
            if not consultation or consultation.status != "COMPLETED":
                messages.error(request, "Amendments can only be appended to completed consultations.")
                return redirect(f"/doctor/consultation/{appointment_id}/")

            amend_form = ConsultationAmendmentForm(request.POST)
            if amend_form.is_valid():
                reason = amend_form.cleaned_data["reason"]
                amendment_note = amend_form.cleaned_data["amendment_note"]
                try:
                    ConsultationService.add_amendment(
                        consultation_id=consultation.id,
                        amendment_note=amendment_note,
                        reason=reason,
                        requesting_user_id=request.user.id,
                        user_roles=request.user.role_names,
                        ip_address=client_ip
                    )
                    messages.success(request, "Clinical amendment attached to consultation successfully.")
                except Exception as e:
                    messages.error(request, f"Error adding amendment: {str(e)}")
            else:
                messages.error(request, "Please provide all required amendment fields.")
            return redirect(f"/doctor/consultation/{appointment_id}/")

    # 5. GET Request: Prepare Workspace Data
    # Calculate patient age
    patient_age = None
    if apt.patient.date_of_birth:
        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        dob = apt.patient.date_of_birth
        patient_age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    # Form defaults
    initial_doc = {}
    if consultation:
        initial_doc = {
            "chief_complaint": consultation.chief_complaint,
            "examination_notes": consultation.examination_notes,
            "diagnosis": consultation.diagnosis,
            "treatment_plan": consultation.treatment_plan,
        }
    else:
        initial_doc = {
            "chief_complaint": apt.reason_for_visit or "",
        }
    doc_form = ConsultationDocumentationForm(initial=initial_doc)
    amendment_form = ConsultationAmendmentForm()

    # Prescriptions and amendments
    amendments = []
    draft_prescription = None
    issued_prescriptions = []
    cancelled_prescriptions = []

    if consultation:
        amendments = list(consultation.amendments.select_related("amended_by").order_by("-created_at"))
        all_rx = list(consultation.prescriptions.prefetch_related("items").order_by("-created_at"))
        for rx in all_rx:
            if rx.status == "DRAFT":
                draft_prescription = rx
            elif rx.status == "ISSUED":
                issued_prescriptions.append(rx)
            elif rx.status == "CANCELLED":
                cancelled_prescriptions.append(rx)

    # Historical completed consultations for this patient (excluding current encounter)
    previous_consultations = list(
        Consultation.objects.filter(
            patient_id=apt.patient_id,
            status="COMPLETED"
        ).exclude(id=consultation.id if consultation else -1)
        .select_related("doctor__user", "appointment")
        .order_by("-completed_at")[:5]
    )

    # Historical issued prescriptions for this patient (excluding current consultation)
    patient_existing_prescriptions = list(
        Prescription.objects.filter(
            patient_id=apt.patient_id,
            status="ISSUED"
        ).exclude(consultation_id=consultation.id if consultation else -1)
        .select_related("doctor__user")
        .prefetch_related("items")
        .order_by("-issued_at")[:5]
    )

    context = {
        "title": f"Consultation Workspace | Dr. {request.user.username}",
        "appointment": apt,
        "patient": apt.patient,
        "patient_age": patient_age,
        "consultation": consultation,
        "doc_form": doc_form,
        "amendment_form": amendment_form,
        "amendments": amendments,
        "draft_prescription": draft_prescription,
        "issued_prescriptions": issued_prescriptions,
        "cancelled_prescriptions": cancelled_prescriptions,
        "previous_consultations": previous_consultations,
        "patient_existing_prescriptions": patient_existing_prescriptions,
        "can_start": apt.status == "CONFIRMED" and not consultation,
        "is_in_progress": consultation is not None and consultation.status == "IN_PROGRESS",
        "is_completed": consultation is not None and consultation.status == "COMPLETED",
    }
    return render(request, "doctor/consultation_workspace.html", context)


# -----------------------------------------------------------------------------
# Phase 4 Step 4B: Patient Medical History & Consultation Records Views
# -----------------------------------------------------------------------------

@login_required
@role_required(RoleEnum.PATIENT.value, allow_admin=False)
def patient_history_view(request):
    """
    Patient Medical History Portal.
    Displays patient's personal completed consultations, diagnoses, doctor treatment plans,
    and verified amendments with pagination. In-progress/draft consultations are strictly excluded.
    """
    profile = ProfileService.get_or_create_patient_profile(request.user.id)
    pat_id = profile["id"] if isinstance(profile, dict) else profile.id

    page_num = 1
    page_param = request.GET.get("page")
    if page_param and page_param.isdigit():
        page_num = max(1, int(page_param))

    history_data = ConsultationService.get_patient_clinical_history(
        patient_id=pat_id,
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        page=page_num,
        page_size=10,
        ip_address=_get_client_ip(request)
    )

    total_consultations = history_data["total_consultations"]
    page_size = history_data["page_size"]
    total_pages = (total_consultations + page_size - 1) // page_size if total_consultations > 0 else 1

    context = {
        "title": "My Medical Records | MediConnect",
        "profile": profile,
        "consultations": history_data["consultations"],
        "prescriptions": history_data["prescriptions"],
        "total_consultations": total_consultations,
        "current_page": page_num,
        "total_pages": total_pages,
        "has_prev": page_num > 1,
        "has_next": page_num < total_pages,
        "prev_page": page_num - 1,
        "next_page": page_num + 1,
    }
    return render(request, "patient/history.html", context)


@login_required
@role_required(RoleEnum.PATIENT.value, allow_admin=False)
def patient_consultation_detail_view(request, consultation_id):
    """
    Patient Consultation Record Details View.
    Displays comprehensive clinical findings, diagnoses, treatment advice, addenda,
    and issued prescriptions for a completed consultation.
    Enforces server-side ownership and guarantees non-completed records are inaccessible.
    """
    client_ip = _get_client_ip(request)

    try:
        consultation = ConsultationService.get_consultation(
            consultation_id=consultation_id,
            requesting_user_id=request.user.id,
            user_roles=request.user.role_names,
            ip_address=client_ip
        )
    except ValueError:
        raise Http404("Consultation record not found.")
    except PermissionDenied:
        raise

    # Double-check completed status: patients can never view in-progress or draft notes
    if consultation.get("status") != "COMPLETED":
        ClinicalAuditService.log_clinical_event(
            action="CONSULTATION_READ",
            resource_type="Consultation",
            resource_id=str(consultation_id),
            actor_id=request.user.id,
            actor_role=RoleEnum.PATIENT.value,
            patient_id=consultation.get("patient_id"),
            ip_address=client_ip,
            outcome="DENIED",
            metadata={"reason": "Patient attempted to access non-completed consultation record."}
        )
        raise PermissionDenied("Access Denied: In-progress clinical consultations cannot be viewed by patients.")

    # Fetch associated issued prescriptions for this consultation
    from apps.core.models import Prescription
    encounter_prescriptions = list(
        Prescription.objects.filter(consultation_id=consultation_id)
        .exclude(status="DRAFT")
        .prefetch_related("items")
        .order_by("-created_at")
    )

    context = {
        "title": f"Consultation Record #{consultation['id']} | MediConnect",
        "consultation": consultation,
        "amendments": consultation.get("amendments", []),
        "prescriptions": encounter_prescriptions,
    }
    return render(request, "patient/consultation_detail.html", context)


@login_required
@role_required(RoleEnum.PATIENT.value, allow_admin=False)
def patient_prescriptions_view(request):
    """
    Patient Electronic Prescriptions Portal.
    Displays patient's official issued prescriptions and medication line-items.
    Drafts are strictly excluded; cancelled prescriptions are clearly separated.
    """
    all_rx = PrescriptionService.list_prescriptions(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names
    )

    active_prescriptions = [p for p in all_rx if p.get("status") == "ISSUED"]
    cancelled_prescriptions = [p for p in all_rx if p.get("status") == "CANCELLED"]

    context = {
        "title": "My Electronic Prescriptions | MediConnect",
        "active_prescriptions": active_prescriptions,
        "cancelled_prescriptions": cancelled_prescriptions,
        "total_active": len(active_prescriptions),
        "total_cancelled": len(cancelled_prescriptions),
    }
    return render(request, "patient/prescriptions.html", context)


# -----------------------------------------------------------------------------
# Phase 4 Step 4C: Digital Prescription Document Downloads
# -----------------------------------------------------------------------------

@login_required
@role_required(RoleEnum.PATIENT.value, allow_admin=False)
def patient_prescription_download_view(request, prescription_id):
    """
    Securely downloads an official signed prescription PDF for the authenticated patient.
    Enforces patient ownership, performs SHA-256 integrity verification,
    streams the file as an attachment, and sets strict no-store headers.
    """
    client_ip = _get_client_ip(request)

    try:
        doc_info = PrescriptionDocumentService.get_document_for_download(
            prescription_id=prescription_id,
            requesting_user_id=request.user.id,
            user_roles=request.user.role_names,
            ip_address=client_ip
        )
    except PermissionDenied:
        raise
    except FileNotFoundError:
        raise Http404("Prescription document file is currently unavailable.")
    except ValueError as e:
        messages.error(request, str(e))
        return redirect("/patient/prescriptions/")
    except Exception as e:
        messages.error(request, f"Document download error: {str(e)}")
        return redirect("/patient/prescriptions/")

    response = FileResponse(
        open(doc_info["file_path"], "rb"),
        as_attachment=True,
        filename=doc_info["filename"],
        content_type=doc_info["content_type"]
    )
    response["Cache-Control"] = "private, no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_prescription_download_view(request, prescription_id):
    """
    Securely downloads an official signed prescription PDF for the prescribing doctor.
    Enforces assigned doctor authorization, performs SHA-256 integrity verification,
    streams the file as an attachment, and sets strict no-store headers.
    """
    client_ip = _get_client_ip(request)

    try:
        doc_info = PrescriptionDocumentService.get_document_for_download(
            prescription_id=prescription_id,
            requesting_user_id=request.user.id,
            user_roles=request.user.role_names,
            ip_address=client_ip
        )
    except PermissionDenied:
        raise
    except FileNotFoundError:
        raise Http404("Prescription document file is currently unavailable.")
    except ValueError as e:
        messages.error(request, str(e))
        return redirect("/doctor/dashboard/")
    except Exception as e:
        messages.error(request, f"Document download error: {str(e)}")
        return redirect("/doctor/dashboard/")

    response = FileResponse(
        open(doc_info["file_path"], "rb"),
        as_attachment=True,
        filename=doc_info["filename"],
        content_type=doc_info["content_type"]
    )
    response["Cache-Control"] = "private, no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


# =============================================================================
# Phase 6 Patient Management & Medical Records Views
# =============================================================================

@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_patients_view(request):
    """
    Administrative Patient Oversight and Registration Dashboard.
    Supports multi-criteria search, pagination, status filtering, and walk-in registration.
    """
    from shared.services.patient_service import PatientService
    from datetime import datetime

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "register":
            username = request.POST.get("username", "").strip()
            email = request.POST.get("email", "").strip()
            phone = request.POST.get("phone", "").strip()
            dob_str = request.POST.get("date_of_birth", "").strip()
            gender = request.POST.get("gender", "").strip()
            blood_group = request.POST.get("blood_group", "UNKNOWN").strip()
            em_name = request.POST.get("emergency_contact_name", "").strip()
            em_phone = request.POST.get("emergency_contact_phone", "").strip()
            address = request.POST.get("address", "").strip()
            med_summary = request.POST.get("medical_history_summary", "").strip()
            client_ip = _get_client_ip(request)

            dob = None
            if dob_str:
                try:
                    dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
                except Exception:
                    pass

            try:
                PatientService.register_patient(
                    username=username,
                    email=email,
                    phone=phone,
                    date_of_birth=dob,
                    gender=gender,
                    blood_group=blood_group,
                    emergency_contact_name=em_name,
                    emergency_contact_phone=em_phone,
                    address=address,
                    medical_history_summary=med_summary,
                    creator_id=request.user.id,
                    client_ip=client_ip
                )
                messages.success(request, f"Patient '{username}' registered successfully.")
            except Exception as e:
                messages.error(request, f"Patient registration failed: {str(e)}")

        return redirect("/admin/patients/")

    # GET
    from shared.services.patient_service import PatientService
    q = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    page_str = request.GET.get("page", "1").strip()
    page = int(page_str) if page_str.isdigit() and int(page_str) > 0 else 1

    is_active = None
    if status_filter == "active":
        is_active = True
    elif status_filter == "inactive":
        is_active = False

    data = PatientService.list_patients(
        search_query=q or None,
        is_active=is_active,
        page=page,
        page_size=20
    )

    context = {
        "patients": data["items"],
        "total": data["total"],
        "page": data["page"],
        "page_size": data["page_size"],
        "total_pages": data["total_pages"],
        "q": q,
        "status_filter": status_filter,
    }
    return render(request, "admin/patients.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_patient_detail_view(request, patient_id: int):
    """
    Administrative Patient Detail and Profile Editor.
    Provides demographic inspection, editing, and appointment history.
    Strictly masks confidential clinical notes and diagnoses.
    """
    from shared.services.patient_service import PatientService
    from datetime import datetime

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update":
            phone = request.POST.get("phone", "").strip()
            dob_str = request.POST.get("date_of_birth", "").strip()
            gender = request.POST.get("gender", "").strip()
            blood_group = request.POST.get("blood_group", "").strip()
            em_name = request.POST.get("emergency_contact_name", "").strip()
            em_phone = request.POST.get("emergency_contact_phone", "").strip()
            address = request.POST.get("address", "").strip()
            is_active_str = request.POST.get("is_active", "true").strip()
            is_active = (is_active_str.lower() == "true")
            client_ip = _get_client_ip(request)

            dob = None
            if dob_str:
                try:
                    dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
                except Exception:
                    pass

            try:
                PatientService.update_patient_profile(
                    patient_id=patient_id,
                    requesting_user_id=request.user.id,
                    user_roles=request.user.role_names,
                    phone=phone,
                    date_of_birth=dob,
                    gender=gender,
                    blood_group=blood_group,
                    emergency_contact_name=em_name,
                    emergency_contact_phone=em_phone,
                    address=address,
                    is_active=is_active,
                    client_ip=client_ip
                )
                messages.success(request, "Patient profile updated successfully.")
            except Exception as e:
                messages.error(request, f"Update failed: {str(e)}")

        return redirect(f"/admin/patients/{patient_id}/")

    # GET
    from shared.services.patient_service import PatientService
    try:
        patient = PatientService.get_patient_detail(
            patient_id=patient_id,
            requesting_user_id=request.user.id,
            user_roles=request.user.role_names
        )
        appointments = PatientService.get_patient_appointments(
            patient_id=patient_id,
            requesting_user_id=request.user.id,
            user_roles=request.user.role_names,
            page=1,
            page_size=10
        )
    except Exception as e:
        messages.error(request, str(e))
        return redirect("/admin/patients/")

    context = {
        "patient": patient,
        "appointments": appointments,
    }
    return render(request, "admin/patient_detail.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
def receptionist_patients_view(request):
    """
    Receptionist Front-Desk Patient Intake Registry and Directory.
    Supports walk-in patient search, new patient registration, and direct visit booking.
    """
    from shared.services.patient_service import PatientService
    from datetime import datetime

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "register":
            username = request.POST.get("username", "").strip()
            email = request.POST.get("email", "").strip()
            phone = request.POST.get("phone", "").strip()
            dob_str = request.POST.get("date_of_birth", "").strip()
            gender = request.POST.get("gender", "").strip()
            blood_group = request.POST.get("blood_group", "UNKNOWN").strip()
            em_name = request.POST.get("emergency_contact_name", "").strip()
            em_phone = request.POST.get("emergency_contact_phone", "").strip()
            address = request.POST.get("address", "").strip()
            client_ip = _get_client_ip(request)

            dob = None
            if dob_str:
                try:
                    dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
                except Exception:
                    pass

            try:
                new_pat = PatientService.register_patient(
                    username=username,
                    email=email,
                    phone=phone,
                    date_of_birth=dob,
                    gender=gender,
                    blood_group=blood_group,
                    emergency_contact_name=em_name,
                    emergency_contact_phone=em_phone,
                    address=address,
                    creator_id=request.user.id,
                    client_ip=client_ip
                )
                messages.success(request, f"Patient '{username}' registered. You may now book an appointment.")
                return redirect(f"/patient/appointments/book/?patient_id={new_pat['id']}")
            except Exception as e:
                messages.error(request, f"Registration failed: {str(e)}")

        return redirect("/receptionist/patients/")

    # GET
    from shared.services.patient_service import PatientService
    q = request.GET.get("q", "").strip()
    data = PatientService.list_patients(search_query=q or None, is_active=True, page=1, page_size=50)

    context = {
        "patients": data["items"],
        "total": data["total"],
        "q": q,
    }
    return render(request, "receptionist/patients.html", context)


# =============================================================================
# Phase 9 Notifications Views
# =============================================================================

@login_required
def notifications_list_view(request):
    """Activity alerts and in-app notifications feed with filtering, pagination, and staging notice."""
    from shared.services.notification_service import NotificationService

    filter_type = request.GET.get("filter", "all").strip().lower()
    unread_only = (filter_type == "unread")
    event_type = request.GET.get("event_type", "").strip() or None
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (ValueError, TypeError):
        page = 1

    res = NotificationService.list_notifications(
        user_id=request.user.id,
        unread_only=unread_only,
        event_type=event_type,
        page=page,
        page_size=15
    )
    unread_count = NotificationService.get_unread_count(user_id=request.user.id)

    context = {
        "notifications": res["items"],
        "total": res["total"],
        "page": res["page"],
        "page_size": res["page_size"],
        "total_pages": res["total_pages"],
        "unread_count": unread_count,
        "selected_filter": filter_type,
        "selected_event_type": event_type or "",
        "table_ready": res.get("table_ready", True),
    }
    return render(request, "notifications.html", context)


@login_required
def notification_mark_read_view(request, notification_id: int):
    """Marks single notification as read for the authenticated recipient."""
    from shared.services.notification_service import NotificationService
    if request.method in ["POST", "PATCH"]:
        NotificationService.mark_as_read(notification_id=notification_id, user_id=request.user.id)
    return redirect("/notifications/")


@login_required
def notifications_read_all_view(request):
    """Marks all unread notifications as read for the authenticated recipient."""
    from shared.services.notification_service import NotificationService
    if request.method in ["POST", "PATCH"]:
        count = NotificationService.mark_all_as_read(user_id=request.user.id)
        if count > 0:
            messages.success(request, f"Marked {count} notifications as read.")
        else:
            messages.info(request, "No unread notifications to mark.")
    return redirect("/notifications/")


# =============================================================================
# Phase 10 Reports & Analytics Views
# =============================================================================

@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_reports_view(request):
    """Executive operational performance dashboard, trends, and breakdown analytics."""
    from shared.services.report_service import ReportService
    from datetime import datetime

    df_str = request.GET.get("date_from", "").strip()
    dt_str = request.GET.get("date_to", "").strip()
    dept_str = request.GET.get("department_id", "").strip()

    df = datetime.strptime(df_str, "%Y-%m-%d").date() if df_str else None
    dt = datetime.strptime(dt_str, "%Y-%m-%d").date() if dt_str else None
    dept_id = int(dept_str) if dept_str.isdigit() else None

    kpis = ReportService.get_operational_kpis(date_from=df, date_to=dt, department_id=dept_id)
    daily_trend = ReportService.get_daily_trend(days=14, department_id=dept_id)
    department_perf = ReportService.get_department_performance(date_from=df, date_to=dt)
    doctor_workload = ReportService.get_doctor_workload(date_from=df, date_to=dt, department_id=dept_id, limit=10)
    departments = DepartmentService.list_departments()

    max_trend_count = max([item["count"] for item in daily_trend] + [1])

    get_params = request.GET.copy()
    base_query_string = get_params.urlencode()

    context = {
        "kpis": kpis,
        "daily_trend": daily_trend,
        "max_trend_count": max_trend_count,
        "department_perf": department_perf,
        "doctor_workload": doctor_workload,
        "departments": departments,
        "date_from": df_str,
        "date_to": dt_str,
        "selected_department_id": dept_str,
        "base_query_string": base_query_string,
    }
    return render(request, "admin/reports.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_report_export_csv_view(request):
    """Exports appointment records to CSV."""
    from shared.services.report_service import ReportService
    from django.http import HttpResponse
    from datetime import datetime, date

    df_str = request.GET.get("date_from", "").strip()
    dt_str = request.GET.get("date_to", "").strip()
    dept_str = request.GET.get("department_id", "").strip()

    df = datetime.strptime(df_str, "%Y-%m-%d").date() if df_str else None
    dt = datetime.strptime(dt_str, "%Y-%m-%d").date() if dt_str else None
    dept_id = int(dept_str) if dept_str.isdigit() else None

    csv_data = ReportService.export_appointments_csv(date_from=df, date_to=dt, department_id=dept_id)
    response = HttpResponse(csv_data, content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="mediconnect_appointments_{date.today().isoformat()}.csv"'
    return response


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_report_export_pdf_view(request):
    """Exports executive report to PDF."""
    from shared.services.report_service import ReportService
    from django.http import HttpResponse
    from datetime import datetime, date

    df_str = request.GET.get("date_from", "").strip()
    dt_str = request.GET.get("date_to", "").strip()
    dept_str = request.GET.get("department_id", "").strip()

    df = datetime.strptime(df_str, "%Y-%m-%d").date() if df_str else None
    dt = datetime.strptime(dt_str, "%Y-%m-%d").date() if dt_str else None
    dept_id = int(dept_str) if dept_str.isdigit() else None

    pdf_bytes = ReportService.export_report_pdf(date_from=df, date_to=dt, department_id=dept_id)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="mediconnect_report_{date.today().isoformat()}.pdf"'
    return response


def microservices_health_check_view(request):
    """
    Diagnostics endpoint verifying frontend-to-backend communication
    across all 7 decoupled MediConnect microservices.
    """
    import httpx
    from django.http import JsonResponse
    from django.conf import settings

    services = {
        "identity": f"{settings.IDENTITY_SERVICE_URL}/health",
        "patient_provider": f"{settings.PATIENT_PROVIDER_SERVICE_URL}/health",
        "appointment": f"{settings.APPOINTMENT_SERVICE_URL}/health",
        "clinical": f"{settings.CLINICAL_SERVICE_URL}/health",
        "notification": f"{settings.NOTIFICATION_SERVICE_URL}/health",
        "telehealth": f"{settings.TELEHEALTH_SERVICE_URL}/health",
        "billing": f"{settings.BILLING_SERVICE_URL}/health",
    }
    
    results = {}
    with httpx.Client(timeout=3.0) as client:
        for name, url in services.items():
            try:
                resp = client.get(url)
                results[name] = {
                    "url": url,
                    "status_code": resp.status_code,
                    "healthy": resp.status_code == 200,
                }
            except Exception as e:
                results[name] = {
                    "url": url,
                    "error": str(e),
                    "healthy": False,
                }
                
    all_healthy = all(r.get("healthy", False) for r in results.values())
    return JsonResponse({
        "status": "healthy" if all_healthy else "degraded",
        "frontend": "operational",
        "services": results
    }, status=200 if all_healthy else 503)


