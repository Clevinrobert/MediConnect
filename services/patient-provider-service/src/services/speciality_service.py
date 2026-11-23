"""
Speciality Service
Business operations for clinical specialities.
"""

from typing import Optional, List
from sqlalchemy import select, or_
from sqlalchemy.orm import Session
from ..models import Speciality, Department


class SpecialityService:
    """Operations for hospital clinical taxonomy specialities."""

    @staticmethod
    def list_specialities(
        db: Session,
        department_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        search_query: Optional[str] = None
    ) -> List[Speciality]:
        """Lists specialities with optional department, active status, and query filters."""
        stmt = select(Speciality)
        if department_id is not None:
            stmt = stmt.where(Speciality.department_id == department_id)
        if is_active is not None:
            stmt = stmt.where(Speciality.is_active == is_active)
        if search_query:
            term = f"%{search_query.strip()}%"
            stmt = stmt.where(or_(Speciality.name.ilike(term), Speciality.code.ilike(term)))
        stmt = stmt.order_by(Speciality.name)
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_speciality(db: Session, speciality_id: int) -> Optional[Speciality]:
        """Retrieves speciality by ID."""
        return db.get(Speciality, speciality_id)

    @staticmethod
    def create_speciality(
        db: Session,
        name: str,
        code: str,
        department_id: int,
        description: str = ""
    ) -> Speciality:
        """Creates a new clinical speciality."""
        clean_name = name.strip()
        clean_code = code.strip().upper()

        dept = db.get(Department, department_id)
        if not dept:
            raise ValueError(f"Department with ID {department_id} not found.")

        if db.scalar(select(Speciality).where(Speciality.name.ilike(clean_name))):
            raise ValueError(f"Speciality with name '{clean_name}' already exists.")
        if db.scalar(select(Speciality).where(Speciality.code == clean_code)):
            raise ValueError(f"Speciality with code '{clean_code}' already exists.")

        spec = Speciality(
            name=clean_name,
            code=clean_code,
            department_id=department_id,
            description=description.strip(),
            is_active=True
        )
        db.add(spec)
        db.commit()
        db.refresh(spec)
        return spec

    @staticmethod
    def update_speciality(db: Session, speciality_id: int, **kwargs) -> Speciality:
        """Updates speciality details."""
        spec = db.get(Speciality, speciality_id)
        if not spec:
            raise ValueError(f"Speciality with ID {speciality_id} not found.")

        if "name" in kwargs and kwargs["name"]:
            clean_name = kwargs["name"].strip()
            existing = db.scalar(select(Speciality).where(Speciality.name.ilike(clean_name), Speciality.id != speciality_id))
            if existing:
                raise ValueError(f"Speciality with name '{clean_name}' already exists.")
            spec.name = clean_name

        if "code" in kwargs and kwargs["code"]:
            clean_code = kwargs["code"].strip().upper()
            existing = db.scalar(select(Speciality).where(Speciality.code == clean_code, Speciality.id != speciality_id))
            if existing:
                raise ValueError(f"Speciality with code '{clean_code}' already exists.")
            spec.code = clean_code

        if "department_id" in kwargs and kwargs["department_id"] is not None:
            dept = db.get(Department, kwargs["department_id"])
            if not dept:
                raise ValueError(f"Department with ID {kwargs['department_id']} not found.")
            spec.department_id = kwargs["department_id"]

        if "description" in kwargs and kwargs["description"] is not None:
            spec.description = kwargs["description"].strip()

        if "is_active" in kwargs and kwargs["is_active"] is not None:
            spec.is_active = kwargs["is_active"]

        db.commit()
        db.refresh(spec)
        return spec
