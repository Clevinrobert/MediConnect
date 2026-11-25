"""
Repository for Notification Templates.
"""

from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.template import NotificationTemplate


class TemplateRepository:
    """Repository operations for NotificationTemplate entity."""

    @staticmethod
    def get_by_id(db: Session, template_id: int) -> Optional[NotificationTemplate]:
        return db.get(NotificationTemplate, template_id)

    @staticmethod
    def get_by_name(db: Session, name: str) -> Optional[NotificationTemplate]:
        stmt = select(NotificationTemplate).where(NotificationTemplate.name == name)
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_by_event_and_channel(
        db: Session, event_type: str, channel: str
    ) -> Optional[NotificationTemplate]:
        stmt = select(NotificationTemplate).where(
            NotificationTemplate.event_type == event_type,
            NotificationTemplate.channel == channel,
            NotificationTemplate.is_active.is_(True),
        )
        return db.execute(stmt).scalars().first()

    @staticmethod
    def list_templates(
        db: Session, active_only: bool = True
    ) -> List[NotificationTemplate]:
        stmt = select(NotificationTemplate)
        if active_only:
            stmt = stmt.where(NotificationTemplate.is_active.is_(True))
        stmt = stmt.order_by(NotificationTemplate.event_type.asc(), NotificationTemplate.channel.asc())
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def create(db: Session, template: NotificationTemplate) -> NotificationTemplate:
        db.add(template)
        db.flush()
        db.refresh(template)
        return template

    @staticmethod
    def update(
        db: Session,
        template_id: int,
        subject_template: Optional[str] = None,
        body_template: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Optional[NotificationTemplate]:
        template = db.get(NotificationTemplate, template_id)
        if not template:
            return None

        if subject_template is not None:
            template.subject_template = subject_template
        if body_template is not None:
            template.body_template = body_template
        if is_active is not None:
            template.is_active = is_active

        db.flush()
        db.refresh(template)
        return template

