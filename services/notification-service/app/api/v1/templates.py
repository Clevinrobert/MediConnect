"""
Notification Templates API Endpoints (Admin RBAC).
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.dependencies import require_role
from app.core.exceptions import NotFoundException, BadRequestException
from app.models.template import NotificationTemplate
from app.repositories.template_repository import TemplateRepository
from app.services.template_service import TemplateService
from app.schemas.template import (
    TemplateCreate,
    TemplateUpdate,
    TemplateResponse,
    TemplateRenderRequest,
    TemplateRenderResponse,
)

router = APIRouter(prefix="/templates", tags=["Templates"])


@router.get("", response_model=List[TemplateResponse])
def list_templates(
    active_only: bool = Query(True, description="Filter active templates"),
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """List notification templates (Admin only)."""
    return TemplateRepository.list_templates(db, active_only=active_only)


@router.post("", response_model=TemplateResponse, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: TemplateCreate,
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """Create a new notification template (Admin only)."""
    existing = TemplateRepository.get_by_name(db, payload.name)
    if existing:
        raise BadRequestException(f"Template '{payload.name}' already exists")

    tmpl = NotificationTemplate(
        name=payload.name,
        event_type=payload.event_type,
        channel=payload.channel,
        subject_template=payload.subject_template,
        body_template=payload.body_template,
        is_active=payload.is_active,
    )
    tmpl = TemplateRepository.create(db, tmpl)
    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.get("/{template_id}", response_model=TemplateResponse)
def get_template(
    template_id: int,
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """Get a template by ID (Admin only)."""
    tmpl = TemplateRepository.get_by_id(db, template_id)
    if not tmpl:
        raise NotFoundException(f"Template {template_id} not found")
    return tmpl


@router.put("/{template_id}", response_model=TemplateResponse)
def update_template(
    template_id: int,
    payload: TemplateUpdate,
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """Update a template (Admin only)."""
    tmpl = TemplateRepository.update(
        db,
        template_id=template_id,
        subject_template=payload.subject_template,
        body_template=payload.body_template,
        is_active=payload.is_active,
    )
    if not tmpl:
        raise NotFoundException(f"Template {template_id} not found")
    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.post("/render", response_model=TemplateRenderResponse)
def test_render_template(
    payload: TemplateRenderRequest,
    current_user: dict = Depends(require_role(["admin", "superuser"])),
    db: Session = Depends(get_db),
):
    """Test safe rendering of a template with sample context (Admin only)."""
    tmpl = TemplateRepository.get_by_name(db, payload.template_name)
    if not tmpl:
        raise NotFoundException(f"Template '{payload.template_name}' not found")

    subject = (
        TemplateService.render_string(tmpl.subject_template, payload.context)
        if tmpl.subject_template
        else None
    )
    body = TemplateService.render_string(tmpl.body_template, payload.context)

    return TemplateRenderResponse(subject=subject, body=body)

