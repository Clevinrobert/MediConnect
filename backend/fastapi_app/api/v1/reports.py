"""
Reports and Analytics API Endpoints
REST endpoints for hospital operational reporting, KPI aggregation,
trends, department and doctor workloads, and CSV/PDF report downloads.
"""

from datetime import datetime, date
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import PlainTextResponse

from dependencies.auth import require_role
from shared.permissions.rbac import RoleEnum
from shared.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/kpis")
def get_operational_kpis(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    doctor_id: Optional[int] = Query(None),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Retrieves operational KPIs and hospital volume metrics."""
    df = datetime.strptime(date_from, "%Y-%m-%d").date() if date_from else None
    dt = datetime.strptime(date_to, "%Y-%m-%d").date() if date_to else None
    return ReportService.get_operational_kpis(df, dt, department_id, doctor_id)


@router.get("/daily-trend")
def get_daily_trend(
    days: int = Query(14, ge=7, le=90),
    department_id: Optional[int] = Query(None),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Returns daily appointment volume trend for charting."""
    return ReportService.get_daily_trend(days, department_id)


@router.get("/departments")
def get_department_performance(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Returns volume, completion, and cancellation statistics grouped by department."""
    df = datetime.strptime(date_from, "%Y-%m-%d").date() if date_from else None
    dt = datetime.strptime(date_to, "%Y-%m-%d").date() if date_to else None
    return ReportService.get_department_performance(df, dt)


@router.get("/doctors")
def get_doctor_workload(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    limit: int = Query(15, ge=1, le=50),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Returns appointment distribution and workload rankings per physician."""
    df = datetime.strptime(date_from, "%Y-%m-%d").date() if date_from else None
    dt = datetime.strptime(date_to, "%Y-%m-%d").date() if date_to else None
    return ReportService.get_doctor_workload(df, dt, department_id, limit)


@router.get("/export/csv")
def export_csv(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    doctor_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Exports appointment records as a downloadable CSV."""
    df = datetime.strptime(date_from, "%Y-%m-%d").date() if date_from else None
    dt = datetime.strptime(date_to, "%Y-%m-%d").date() if date_to else None
    csv_data = ReportService.export_appointments_csv(df, dt, department_id, doctor_id, status_filter)
    filename = f"mediconnect_appointments_{date.today().isoformat()}.csv"
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/export/pdf")
def export_pdf(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    current_user: dict = Depends(require_role([RoleEnum.ADMIN.value]))
):
    """Generates and downloads an executive PDF operational report."""
    df = datetime.strptime(date_from, "%Y-%m-%d").date() if date_from else None
    dt = datetime.strptime(date_to, "%Y-%m-%d").date() if date_to else None
    pdf_bytes = ReportService.export_report_pdf(df, dt, department_id)
    filename = f"mediconnect_executive_report_{date.today().isoformat()}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

