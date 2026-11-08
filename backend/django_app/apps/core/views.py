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

    total_appointments = Appointment.objects.count()
    todays_appointments = Appointment.objects.filter(appointment_date=today).count()
    upcoming_appointments = Appointment.objects.filter(
        appointment_date__gt=today,
        status__in=["CONFIRMED", "PENDING"]
    ).count()
    completed_appointments = Appointment.objects.filter(status="COMPLETED").count()
    cancelled_appointments = Appointment.objects.filter(status="CANCELLED").count()
    pending_appointments = Appointment.objects.filter(status="PENDING").count()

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
        "recent_appointments": recent_operational,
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
                messages.success(request, "Appointment cancelled.")
            except Exception as e:
                messages.error(request, f"Operation failed: {str(e)}")

    return redirect("/receptionist/appointments/")


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_appointments_view(request):
    """Master oversight list of all hospital appointments for system administrators."""
    apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names
    )
    context = {
        "appointments": apts,
    }
    return render(request, "admin/appointments.html", context)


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
        items.append({
            "medication_name": name_clean,
            "strength": strengths[i].strip() if i < len(strengths) else "",
            "dosage": dosages[i].strip() if i < len(dosages) else "",
            "route": routes[i].strip() if i < len(routes) else "Oral",
            "frequency": frequencies[i].strip() if i < len(frequencies) else "",
            "duration": durations[i].strip() if i < len(durations) else "",
            "quantity": quantities[i].strip() if i < len(quantities) else "",
            "instructions": instructions[i].strip() if i < len(instructions) else "",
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

                    # Also save draft prescription if items were provided
                    med_names = request.POST.getlist("medication_name[]") or request.POST.getlist("medication_name")
                    if any(m.strip() for m in med_names):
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
