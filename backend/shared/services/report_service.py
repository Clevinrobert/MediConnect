"""
Report Service
Authoritative shared business logic for hospital operational reports,
analytics aggregations, CSV data exports, and ReportLab PDF executive summaries.
"""

import io
import csv
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import Appointment, Department, DoctorProfile, PatientProfile


class ReportService:
    """Service layer providing operational aggregations, analytics, and reporting exports."""

    @staticmethod
    def get_operational_kpis(
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None,
        doctor_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Calculates global operational volume, statuses, and cancellation/no-show rates."""
        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()

        qs = Appointment.objects.all()
        if date_from:
            qs = qs.filter(appointment_date__gte=date_from)
        if date_to:
            qs = qs.filter(appointment_date__lte=date_to)
        if department_id:
            qs = qs.filter(doctor__department_id=department_id)
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)

        agg = qs.aggregate(
            total=Count("id"),
            today=Count("id", filter=Q(appointment_date=today)),
            upcoming=Count("id", filter=Q(appointment_date__gt=today, status__in=["PENDING", "CONFIRMED"])),
            pending=Count("id", filter=Q(status="PENDING")),
            confirmed=Count("id", filter=Q(status="CONFIRMED")),
            in_progress=Count("id", filter=Q(status="IN_PROGRESS")),
            completed=Count("id", filter=Q(status="COMPLETED")),
            cancelled=Count("id", filter=Q(status="CANCELLED")),
            no_show=Count("id", filter=Q(status="NO_SHOW")),
        )

        total = agg["total"] or 0
        cancelled = agg["cancelled"] or 0
        no_show = agg["no_show"] or 0

        cancellation_rate = round((cancelled / total * 100), 1) if total > 0 else 0.0
        no_show_rate = round((no_show / total * 100), 1) if total > 0 else 0.0

        total_patients = PatientProfile.objects.filter(user__is_active=True).count()
        total_doctors = DoctorProfile.objects.filter(user__is_active=True).count()
        total_departments = Department.objects.filter(is_active=True).count()

        return {
            "total_appointments": total,
            "today_appointments": agg["today"] or 0,
            "upcoming_appointments": agg["upcoming"] or 0,
            "pending_appointments": agg["pending"] or 0,
            "confirmed_appointments": agg["confirmed"] or 0,
            "in_progress_appointments": agg["in_progress"] or 0,
            "completed_appointments": agg["completed"] or 0,
            "cancelled_appointments": cancelled,
            "no_show_appointments": no_show,
            "cancellation_rate_percentage": cancellation_rate,
            "no_show_rate_percentage": no_show_rate,
            "total_patients": total_patients,
            "total_doctors": total_doctors,
            "total_departments": total_departments,
        }

    @staticmethod
    def get_daily_trend(
        days: int = 14,
        department_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Returns appointment counts for each day over the specified past day range."""
        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()
        start_date = today - timedelta(days=days - 1)

        qs = Appointment.objects.filter(appointment_date__gte=start_date, appointment_date__lte=today)
        if department_id:
            qs = qs.filter(doctor__department_id=department_id)

        counts = qs.values("appointment_date").annotate(count=Count("id"))
        count_map = {c["appointment_date"]: c["count"] for c in counts}

        trend = []
        for i in range(days):
            d = start_date + timedelta(days=i)
            trend.append({
                "date": d.isoformat(),
                "label": d.strftime("%b %d"),
                "count": count_map.get(d, 0)
            })
        return trend

    @staticmethod
    def get_department_performance(
        date_from: Optional[date] = None,
        date_to: Optional[date] = None
    ) -> List[Dict[str, Any]]:
        """Aggregates appointment volumes, completions, and cancellations per department."""
        qs = Appointment.objects.select_related("doctor__department").filter(doctor__department__isnull=False)
        if date_from:
            qs = qs.filter(appointment_date__gte=date_from)
        if date_to:
            qs = qs.filter(appointment_date__lte=date_to)

        dept_aggs = (
            qs.values("doctor__department__id", "doctor__department__name")
            .annotate(
                total=Count("id"),
                completed=Count("id", filter=Q(status="COMPLETED")),
                cancelled=Count("id", filter=Q(status="CANCELLED")),
            )
            .order_by("-total")
        )

        results = []
        for d in dept_aggs:
            total = d["total"]
            cancelled = d["cancelled"]
            c_rate = round((cancelled / total * 100), 1) if total > 0 else 0.0
            results.append({
                "department_id": d["doctor__department__id"],
                "department_name": d["doctor__department__name"],
                "total_appointments": total,
                "completed_appointments": d["completed"],
                "cancelled_appointments": cancelled,
                "cancellation_rate": c_rate
            })
        return results

    @staticmethod
    def get_doctor_workload(
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None,
        limit: int = 15
    ) -> List[Dict[str, Any]]:
        """Aggregates appointment workload per physician."""
        qs = Appointment.objects.select_related("doctor__user", "doctor__department").filter(doctor__isnull=False)
        if date_from:
            qs = qs.filter(appointment_date__gte=date_from)
        if date_to:
            qs = qs.filter(appointment_date__lte=date_to)
        if department_id:
            qs = qs.filter(doctor__department_id=department_id)

        doctor_aggs = (
            qs.values(
                "doctor__id",
                "doctor__user__username",
                "doctor__department__name"
            )
            .annotate(
                total=Count("id"),
                completed=Count("id", filter=Q(status="COMPLETED")),
                cancelled=Count("id", filter=Q(status="CANCELLED")),
            )
            .order_by("-total")[:limit]
        )

        results = []
        for doc in doctor_aggs:
            results.append({
                "doctor_id": doc["doctor__id"],
                "doctor_name": f"Dr. {doc['doctor__user__username']}",
                "department_name": doc["doctor__department__name"] or "General",
                "total_appointments": doc["total"],
                "completed_appointments": doc["completed"],
                "cancelled_appointments": doc["cancelled"]
            })
        return results

    @staticmethod
    def export_appointments_csv(
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None,
        doctor_id: Optional[int] = None,
        status: Optional[str] = None
    ) -> str:
        """Exports filtered appointments into a standardized CSV document."""
        qs = Appointment.objects.select_related(
            "patient__user", "doctor__user", "doctor__department"
        ).order_by("-appointment_date", "-start_time")

        if date_from:
            qs = qs.filter(appointment_date__gte=date_from)
        if date_to:
            qs = qs.filter(appointment_date__lte=date_to)
        if department_id:
            qs = qs.filter(doctor__department_id=department_id)
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        if status:
            qs = qs.filter(status=status)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Appointment ID",
            "Date",
            "Start Time",
            "End Time",
            "Patient Username",
            "Patient Email",
            "Doctor Name",
            "Department",
            "Type",
            "Status",
            "Cancellation Reason"
        ])

        for apt in qs:
            p_name = apt.patient.user.username if (apt.patient and apt.patient.user) else "Unknown"
            p_email = apt.patient.user.email if (apt.patient and apt.patient.user) else ""
            d_name = f"Dr. {apt.doctor.user.username}" if (apt.doctor and apt.doctor.user) else "Unknown"
            dept_name = apt.doctor.department.name if (apt.doctor and apt.doctor.department) else "General"
            writer.writerow([
                apt.id,
                apt.appointment_date.isoformat(),
                apt.start_time.strftime("%H:%M"),
                apt.end_time.strftime("%H:%M"),
                p_name,
                p_email,
                d_name,
                dept_name,
                apt.appointment_type,
                apt.status,
                apt.cancellation_reason or ""
            ])

        return output.getvalue()

    @staticmethod
    def export_report_pdf(
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        department_id: Optional[int] = None
    ) -> bytes:
        """Generates an executive ReportLab PDF operational report."""
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

        kpis = ReportService.get_operational_kpis(date_from, date_to, department_id)
        dept_perf = ReportService.get_department_performance(date_from, date_to)

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Heading1"],
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#0f172a")
        )
        sub_style = ParagraphStyle(
            "ReportSub",
            parent=styles["Normal"],
            fontSize=10,
            textColor=colors.HexColor("#64748b")
        )

        elements = []
        elements.append(Paragraph("MediConnect Hospital Operational Summary", title_style))
        elements.append(Paragraph(f"Generated: {timezone.now().strftime('%Y-%m-%d %H:%M UTC')} &bull; Executive Performance Overview", sub_style))
        elements.append(Spacer(1, 16))

        # KPI Summary Table
        kpi_data = [
            ["Metric", "Value", "Metric", "Value"],
            ["Total Appointments", str(kpis["total_appointments"]), "Completed Encounters", str(kpis["completed_appointments"])],
            ["Today's Volume", str(kpis["today_appointments"]), "Upcoming Encounters", str(kpis["upcoming_appointments"])],
            ["Cancelled Bookings", str(kpis["cancelled_appointments"]), "Cancellation Rate", f"{kpis['cancellation_rate_percentage']}%"],
            ["No-Show Count", str(kpis["no_show_appointments"]), "No-Show Rate", f"{kpis['no_show_rate_percentage']}%"],
            ["Registered Patients", str(kpis["total_patients"]), "Active Doctors", str(kpis["total_doctors"])],
        ]
        t_kpi = Table(kpi_data, colWidths=[150, 110, 150, 110])
        t_kpi.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ]))
        elements.append(t_kpi)
        elements.append(Spacer(1, 20))

        # Department Table
        elements.append(Paragraph("Clinical Department Breakdown", styles["Heading2"]))
        elements.append(Spacer(1, 8))
        dept_data = [["Department", "Total", "Completed", "Cancelled", "Cancel Rate"]]
        for d in dept_perf[:10]:
            dept_data.append([
                d["department_name"],
                str(d["total_appointments"]),
                str(d["completed_appointments"]),
                str(d["cancelled_appointments"]),
                f"{d['cancellation_rate']}%"
            ])
        t_dept = Table(dept_data, colWidths=[180, 85, 85, 85, 85])
        t_dept.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284c7")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ]))
        elements.append(t_dept)

        doc.build(elements)
        pdf_bytes = buffer.getvalue()
        buffer.close()
        return pdf_bytes

