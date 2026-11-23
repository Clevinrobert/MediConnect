"""
Department Service
Business operations for clinical departments.
"""

from typing import Optional, List, Dict, Any
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, selectinload
from ..models import Department, Speciality, DoctorProfile


class DepartmentService:
    """Operations for hospital clinical taxonomy departments."""

    @staticmethod
    def list_departments(
        db: Session,
        is_active: Optional[bool] = None,
        search_query: Optional[str] = None
    ) -> List[Department]:
        """Lists clinical departments with optional active and query filters."""
        stmt = select(Department)
        if is_active is not None:
            stmt = stmt.where(Department.is_active == is_active)
        if search_query:
            term = f"%{search_query.strip()}%"
            stmt = stmt.where(
                or_(Department.name.ilike(term), Department.code.ilike(term), Department.description.ilike(term))
            )
        stmt = stmt.order_by(Department.name)
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_department(db: Session, department_id: int) -> Optional[Department]:
        """Retrieves department by ID with eager loading of active specialities."""
        stmt = (
            select(Department)
            .where(Department.id == department_id)
            .options(selectinload(Department.specialities))
        )
        return db.scalar(stmt)

    @staticmethod
    def create_department(
        db: Session,
        name: str,
        code: str,
        description: str = "",
        head_of_department_id: Optional[int] = None
    ) -> Department:
        """Creates a new clinical department."""
        clean_name = name.strip()
        clean_code = code.strip().upper()

        # Check unique constraints
        if db.scalar(select(Department).where(Department.name.ilike(clean_name))):
            raise ValueError(f"Department with name '{clean_name}' already exists.")
        if db.scalar(select(Department).where(Department.code == clean_code)):
            raise ValueError(f"Department with code '{clean_code}' already exists.")

        if head_of_department_id:
            hod = db.get(DoctorProfile, head_of_department_id)
            if not hod:
                raise ValueError(f"Doctor with ID {head_of_department_id} not found for Head of Department.")

        dept = Department(
            name=clean_name,
            code=clean_code,
            description=description.strip(),
            head_of_department_id=head_of_department_id,
            is_active=True
        )
        db.add(dept)
        db.commit()
        db.refresh(dept)
        return dept

    @staticmethod
    def update_department(db: Session, department_id: int, **kwargs) -> Department:
        """Updates department details."""
        dept = db.get(Department, department_id)
        if not dept:
            raise ValueError(f"Department with ID {department_id} not found.")

        if "name" in kwargs and kwargs["name"]:
            clean_name = kwargs["name"].strip()
            existing = db.scalar(select(Department).where(Department.name.ilike(clean_name), Department.id != department_id))
            if existing:
                raise ValueError(f"Department with name '{clean_name}' already exists.")
            dept.name = clean_name

        if "code" in kwargs and kwargs["code"]:
            clean_code = kwargs["code"].strip().upper()
            existing = db.scalar(select(Department).where(Department.code == clean_code, Department.id != department_id))
            if existing:
                raise ValueError(f"Department with code '{clean_code}' already exists.")
            dept.code = clean_code

        if "description" in kwargs and kwargs["description"] is not None:
            dept.description = kwargs["description"].strip()

        if "head_of_department_id" in kwargs:
            hod_id = kwargs["head_of_department_id"]
            if hod_id is not None:
                hod = db.get(DoctorProfile, hod_id)
                if not hod:
                    raise ValueError(f"Doctor with ID {hod_id} not found for Head of Department.")
            dept.head_of_department_id = hod_id

        if "is_active" in kwargs and kwargs["is_active"] is not None:
            dept.is_active = kwargs["is_active"]

        db.commit()
        db.refresh(dept)
        return dept

    @staticmethod
    def set_department_status(db: Session, department_id: int, is_active: bool) -> Department:
        """Toggles active status of a department."""
        dept = db.get(Department, department_id)
        if not dept:
            raise ValueError(f"Department with ID {department_id} not found.")
        dept.is_active = is_active
        db.commit()
        db.refresh(dept)
        return dept
