"""
Department Service
Shared business logic for hospital clinical departments and medical specialities.
Accessible by both Django views and FastAPI REST endpoints.
"""

from typing import Optional, Dict, Any, List
from django.db import transaction


class DepartmentService:
    """Centralized service for managing departments and specialities."""

    @staticmethod
    def list_departments(is_active: Optional[bool] = True) -> List[Dict[str, Any]]:
        """Lists departments, optionally filtered by active status."""
        from apps.core.models import Department
        qs = Department.objects.select_related("head_of_department__user").prefetch_related("specialities").all()
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        
        result = []
        for dept in qs:
            hod_name = None
            if dept.head_of_department and dept.head_of_department.user:
                hod_name = f"Dr. {dept.head_of_department.user.username}"
            result.append({
                "id": dept.id,
                "name": dept.name,
                "code": dept.code,
                "description": dept.description,
                "head_of_department_id": dept.head_of_department_id,
                "head_of_department_name": hod_name,
                "is_active": dept.is_active,
                "speciality_count": dept.specialities.filter(is_active=True).count(),
                "created_at": dept.created_at.isoformat() if dept.created_at else None,
            })
        return result

    @staticmethod
    def get_department(department_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves a single department with its nested active specialities."""
        from apps.core.models import Department
        dept = Department.objects.filter(id=department_id).select_related("head_of_department__user").prefetch_related("specialities").first()
        if not dept:
            return None

        hod_name = None
        if dept.head_of_department and dept.head_of_department.user:
            hod_name = f"Dr. {dept.head_of_department.user.username}"

        specs = [
            {
                "id": s.id,
                "name": s.name,
                "code": s.code,
                "description": s.description,
                "is_active": s.is_active,
            }
            for s in dept.specialities.filter(is_active=True)
        ]

        return {
            "id": dept.id,
            "name": dept.name,
            "code": dept.code,
            "description": dept.description,
            "head_of_department_id": dept.head_of_department_id,
            "head_of_department_name": hod_name,
            "is_active": dept.is_active,
            "specialities": specs,
            "created_at": dept.created_at.isoformat() if dept.created_at else None,
        }

    @staticmethod
    def create_department(name: str, code: str, description: str = "", head_of_department_id: Optional[int] = None) -> Dict[str, Any]:
        """Creates a new clinical department."""
        from apps.core.models import Department
        clean_name = name.strip()
        clean_code = code.strip().upper()

        if not clean_name:
            raise ValueError("Department name is required.")
        if not clean_code:
            raise ValueError("Department code is required.")

        dept = Department.objects.create(
            name=clean_name,
            code=clean_code,
            description=description.strip(),
            head_of_department_id=head_of_department_id,
            is_active=True
        )
        return {
            "id": dept.id,
            "name": dept.name,
            "code": dept.code,
            "description": dept.description,
            "head_of_department_id": dept.head_of_department_id,
            "is_active": dept.is_active,
        }

    @staticmethod
    def update_department(department_id: int, **data) -> Optional[Dict[str, Any]]:
        """Updates department attributes."""
        from apps.core.models import Department
        dept = Department.objects.filter(id=department_id).first()
        if not dept:
            return None

        if "name" in data and data["name"]:
            dept.name = data["name"].strip()
        if "code" in data and data["code"]:
            dept.code = data["code"].strip().upper()
        if "description" in data:
            dept.description = data["description"].strip()
        if "is_active" in data:
            dept.is_active = bool(data["is_active"])
        if "head_of_department_id" in data:
            dept.head_of_department_id = data["head_of_department_id"]

        dept.save()
        return DepartmentService.get_department(dept.id)

    @staticmethod
    def list_specialities(department_id: Optional[int] = None, is_active: Optional[bool] = True) -> List[Dict[str, Any]]:
        """Lists specialities, optionally filtered by department or active state."""
        from apps.core.models import Speciality
        qs = Speciality.objects.select_related("department").all()
        if department_id:
            qs = qs.filter(department_id=department_id)
        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        return [
            {
                "id": s.id,
                "name": s.name,
                "code": s.code,
                "department_id": s.department_id,
                "department_name": s.department.name,
                "department_code": s.department.code,
                "description": s.description,
                "is_active": s.is_active,
            }
            for s in qs
        ]

    @staticmethod
    def create_speciality(name: str, code: str, department_id: int, description: str = "") -> Dict[str, Any]:
        """Creates a new speciality assigned to a department."""
        from apps.core.models import Speciality, Department
        clean_name = name.strip()
        clean_code = code.strip().upper()

        if not clean_name:
            raise ValueError("Speciality name is required.")
        if not clean_code:
            raise ValueError("Speciality code is required.")
        if not Department.objects.filter(id=department_id).exists():
            raise ValueError(f"Department ID {department_id} does not exist.")

        spec = Speciality.objects.create(
            name=clean_name,
            code=clean_code,
            department_id=department_id,
            description=description.strip(),
            is_active=True
        )
        return {
            "id": spec.id,
            "name": spec.name,
            "code": spec.code,
            "department_id": spec.department_id,
            "description": spec.description,
            "is_active": spec.is_active,
        }

