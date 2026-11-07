"""
Core Views
Controllers for landing, role-protected dashboards, user profiles, doctor directory,
department management, doctor scheduling, and appointment booking engines.
"""

from datetime import datetime, date, time, timedelta
from functools import wraps
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from shared.permissions.rbac import RoleEnum, has_role, get_role_redirect_url
from shared.services.department_service import DepartmentService
from shared.services.profile_service import ProfileService
from shared.services.scheduling_service import SchedulingService
from shared.services.appointment_service import AppointmentService, AppointmentConflictError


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
    """Patient Portal Dashboard with profile readiness, appointment metrics, and quick action links."""
    profile = ProfileService.get_or_create_patient_profile(request.user.id)
    departments = DepartmentService.list_departments()
    upcoming_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        upcoming_only=True
    )
    context = {
        "title": "Patient Portal",
        "user": request.user,
        "profile": profile,
        "departments_count": len(departments),
        "upcoming_count": len(upcoming_apts),
        "roles": request.user.role_names,
    }
    return render(request, "patient/dashboard.html", context)


@login_required
@role_required(RoleEnum.DOCTOR.value)
def doctor_dashboard_view(request):
    """Doctor Portal Dashboard with clinical profile summary and schedule oversight."""
    profile = ProfileService.get_or_create_doctor_profile(request.user.id)
    today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
    todays_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        target_date=today,
        status="CONFIRMED"
    )
    upcoming_apts = AppointmentService.list_appointments(
        requesting_user_id=request.user.id,
        user_roles=request.user.role_names,
        upcoming_only=True
    )
    context = {
        "title": "Doctor Portal",
        "user": request.user,
        "profile": profile,
        "todays_count": len(todays_apts),
        "upcoming_count": len(upcoming_apts),
        "roles": request.user.role_names,
    }
    return render(request, "doctor/dashboard.html", context)


@login_required
@role_required(RoleEnum.ADMIN.value)
def admin_dashboard_view(request):
    """Hospital Administration Hub with operational metrics."""
    from apps.accounts.models import User
    from apps.core.models import DoctorProfile, Appointment

    departments = DepartmentService.list_departments()
    total_users = User.objects.count()
    active_doctors = DoctorProfile.objects.filter(is_active=True).count()
    total_appointments = Appointment.objects.count()

    context = {
        "title": "Hospital Administration Portal",
        "user": request.user,
        "departments_count": len(departments),
        "total_users": total_users,
        "active_doctors": active_doctors,
        "total_appointments": total_appointments,
        "roles": request.user.role_names,
    }
    return render(request, "admin/dashboard.html", context)


@login_required
@role_required(RoleEnum.RECEPTIONIST.value)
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
