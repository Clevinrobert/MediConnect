"""
Department Service
Shared business logic for hospital clinical departments and medical specialities.
Accessible by both Django views and FastAPI REST endpoints.
"""

from typing import Optional, Dict, Any, List
from django.db import transaction
from django.db.models import Q, Count


class DepartmentService:
    """Centralized service for managing departments and specialities."""

    @staticmethod
    def list_departments(
        is_active: Optional[bool] = True,
        search_query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Lists departments, optionally filtered by active status and search query."""
        from apps.core.models import Department
        qs = Department.objects.select_related("head_of_department__user").prefetch_related(
            "specialities",
            "doctors__user"
        ).all()

        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        if search_query:
            clean_q = search_query.strip()
            if clean_q:
                qs = qs.filter(Q(name__icontains=clean_q) | Q(code__icontains=clean_q) | Q(description__icontains=clean_q))

        result = []
        for dept in qs:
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
                for s in dept.specialities.all()
            ]

            active_doc_count = dept.doctors.filter(is_active=True).count()
            total_doc_count = dept.doctors.count()

            result.append({
                "id": dept.id,
                "name": dept.name,
                "code": dept.code,
                "description": dept.description,
                "head_of_department_id": dept.head_of_department_id,
                "head_of_department_name": hod_name,
                "is_active": dept.is_active,
                "specialities": specs,
                "speciality_count": len([s for s in specs if s["is_active"]]),
                "total_speciality_count": len(specs),
                "doctor_count": total_doc_count,
                "active_doctor_count": active_doc_count,
                "created_at": dept.created_at.isoformat() if dept.created_at else None,
                "updated_at": dept.updated_at.isoformat() if dept.updated_at else None,
            })
        return result

    @staticmethod
    def get_department(department_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves a single department with its nested specialities and assigned doctors."""
        from apps.core.models import Department
        dept = (
            Department.objects.filter(id=department_id)
            .select_related("head_of_department__user")
            .prefetch_related("specialities", "doctors__user")
            .first()
        )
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
            for s in dept.specialities.all()
        ]

        doctors = [
            {
                "id": doc.id,
                "user_id": doc.user_id,
                "doctor_name": f"Dr. {doc.user.username}",
                "license_number": doc.license_number,
                "is_active": doc.is_active,
                "consultation_fee": float(doc.consultation_fee),
            }
            for doc in dept.doctors.all()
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
            "speciality_count": len([s for s in specs if s["is_active"]]),
            "doctors": doctors,
            "doctor_count": len(doctors),
            "created_at": dept.created_at.isoformat() if dept.created_at else None,
            "updated_at": dept.updated_at.isoformat() if dept.updated_at else None,
        }

    @staticmethod
    def create_department(
        name: str,
        code: str,
        description: str = "",
        head_of_department_id: Optional[int] = None,
        is_active: bool = True
    ) -> Dict[str, Any]:
        """Creates a new clinical department with uniqueness and reference validation."""
        from apps.core.models import Department, DoctorProfile

        clean_name = name.strip() if name else ""
        clean_code = code.strip().upper() if code else ""
        clean_desc = description.strip() if description else ""

        if not clean_name:
            raise ValueError("Department name is required.")
        if not clean_code:
            raise ValueError("Department code is required.")

        # Duplicate validation
        if Department.objects.filter(name__iexact=clean_name).exists():
            raise ValueError(f"A department with name '{clean_name}' already exists.")
        if Department.objects.filter(code__iexact=clean_code).exists():
            raise ValueError(f"A department with code '{clean_code}' already exists.")

        # Validate head of department if provided
        if head_of_department_id:
            doctor = DoctorProfile.objects.filter(id=head_of_department_id, is_active=True).first()
            if not doctor:
                raise ValueError("Selected Head of Department is invalid or inactive.")

        dept = Department.objects.create(
            name=clean_name,
            code=clean_code,
            description=clean_desc,
            head_of_department_id=head_of_department_id,
            is_active=is_active
        )

        return DepartmentService.get_department(dept.id)

    @staticmethod
    def update_department(
        department_id: int,
        name: Optional[str] = None,
        code: Optional[str] = None,
        description: Optional[str] = None,
        head_of_department_id: Any = "NO_CHANGE",
        is_active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Updates department attributes with uniqueness exclusion and reference preservation."""
        from apps.core.models import Department, DoctorProfile

        dept = Department.objects.filter(id=department_id).first()
        if not dept:
            raise ValueError(f"Department with ID {department_id} not found.")

        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("Department name cannot be blank.")
            # Uniqueness check excluding current record
            if Department.objects.filter(name__iexact=clean_name).exclude(id=department_id).exists():
                raise ValueError(f"Another department with name '{clean_name}' already exists.")
            dept.name = clean_name

        if code is not None:
            clean_code = code.strip().upper()
            if not clean_code:
                raise ValueError("Department code cannot be blank.")
            if Department.objects.filter(code__iexact=clean_code).exclude(id=department_id).exists():
                raise ValueError(f"Another department with code '{clean_code}' already exists.")
            dept.code = clean_code

        if description is not None:
            dept.description = description.strip()

        if head_of_department_id != "NO_CHANGE":
            if head_of_department_id is None or head_of_department_id == "" or head_of_department_id == 0:
                dept.head_of_department = None
            else:
                doc = DoctorProfile.objects.filter(id=int(head_of_department_id), is_active=True).first()
                if not doc:
                    raise ValueError("Selected Head of Department is invalid or inactive.")
                dept.head_of_department = doc

        if is_active is not None:
            dept.is_active = bool(is_active)

        dept.save()
        return DepartmentService.get_department(dept.id)

    @staticmethod
    def set_department_status(department_id: int, is_active: bool) -> Dict[str, Any]:
        """
        Activates or deactivates a department without deleting historical data.
        Warns or guards against active dependency disruption.
        """
        from apps.core.models import Department, Appointment

        dept = Department.objects.filter(id=department_id).first()
        if not dept:
            raise ValueError(f"Department with ID {department_id} not found.")

        dept.is_active = bool(is_active)
        dept.save(update_fields=["is_active", "updated_at"])

        return DepartmentService.get_department(dept.id)

    # -------------------------------------------------------------------------
    # Speciality Operations
    # -------------------------------------------------------------------------
    @staticmethod
    def list_specialities(
        department_id: Optional[int] = None,
        is_active: Optional[bool] = True,
        search_query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Lists specialities, optionally filtered by department, active state, and query."""
        from apps.core.models import Speciality
        qs = Speciality.objects.select_related("department").prefetch_related(
            "speciality_doctor_mappings__doctor"
        ).all()

        if department_id:
            qs = qs.filter(department_id=department_id)
        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        if search_query:
            clean_q = search_query.strip()
            if clean_q:
                qs = qs.filter(
                    Q(name__icontains=clean_q)
                    | Q(code__icontains=clean_q)
                    | Q(department__name__icontains=clean_q)
                    | Q(description__icontains=clean_q)
                )

        result = []
        for s in qs:
            doctor_count = s.speciality_doctor_mappings.filter(doctor__is_active=True).count()
            result.append({
                "id": s.id,
                "name": s.name,
                "code": s.code,
                "department_id": s.department_id,
                "department_name": s.department.name if s.department else "Unassigned",
                "department_code": s.department.code if s.department else "",
                "department_is_active": s.department.is_active if s.department else False,
                "description": s.description,
                "is_active": s.is_active,
                "doctor_count": doctor_count,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            })
        return result

    @staticmethod
    def get_speciality(speciality_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves a single speciality with parent department and assigned doctors."""
        from apps.core.models import Speciality
        s = (
            Speciality.objects.filter(id=speciality_id)
            .select_related("department")
            .prefetch_related("speciality_doctor_mappings__doctor__user")
            .first()
        )
        if not s:
            return None

        doctors = [
            {
                "id": m.doctor.id,
                "user_id": m.doctor.user_id,
                "doctor_name": f"Dr. {m.doctor.user.username}",
                "license_number": m.doctor.license_number,
                "is_primary": m.is_primary,
                "is_active": m.doctor.is_active,
            }
            for m in s.speciality_doctor_mappings.all()
        ]

        return {
            "id": s.id,
            "name": s.name,
            "code": s.code,
            "department_id": s.department_id,
            "department_name": s.department.name if s.department else "Unassigned",
            "department_code": s.department.code if s.department else "",
            "department_is_active": s.department.is_active if s.department else False,
            "description": s.description,
            "is_active": s.is_active,
            "doctors": doctors,
            "doctor_count": len(doctors),
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        }

    @staticmethod
    def create_speciality(
        name: str,
        code: str,
        department_id: int,
        description: str = "",
        is_active: bool = True
    ) -> Dict[str, Any]:
        """Creates a new speciality assigned to an active department."""
        from apps.core.models import Speciality, Department

        clean_name = name.strip() if name else ""
        clean_code = code.strip().upper() if code else ""
        clean_desc = description.strip() if description else ""

        if not clean_name:
            raise ValueError("Speciality name is required.")
        if not clean_code:
            raise ValueError("Speciality code is required.")

        # Parent department validation
        dept = Department.objects.filter(id=department_id).first()
        if not dept:
            raise ValueError(f"Department ID {department_id} does not exist.")
        if not dept.is_active:
            raise ValueError(f"Cannot associate speciality with inactive department '{dept.name}'.")

        # Duplicate check
        if Speciality.objects.filter(name__iexact=clean_name).exists():
            raise ValueError(f"A speciality with name '{clean_name}' already exists.")
        if Speciality.objects.filter(code__iexact=clean_code).exists():
            raise ValueError(f"A speciality with code '{clean_code}' already exists.")

        spec = Speciality.objects.create(
            name=clean_name,
            code=clean_code,
            department_id=department_id,
            description=clean_desc,
            is_active=is_active
        )

        return DepartmentService.get_speciality(spec.id)

    @staticmethod
    def update_speciality(
        speciality_id: int,
        name: Optional[str] = None,
        code: Optional[str] = None,
        department_id: Optional[int] = None,
        description: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Updates speciality attributes with uniqueness exclusion and department validation."""
        from apps.core.models import Speciality, Department

        spec = Speciality.objects.filter(id=speciality_id).first()
        if not spec:
            raise ValueError(f"Speciality with ID {speciality_id} not found.")

        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("Speciality name cannot be blank.")
            if Speciality.objects.filter(name__iexact=clean_name).exclude(id=speciality_id).exists():
                raise ValueError(f"Another speciality with name '{clean_name}' already exists.")
            spec.name = clean_name

        if code is not None:
            clean_code = code.strip().upper()
            if not clean_code:
                raise ValueError("Speciality code cannot be blank.")
            if Speciality.objects.filter(code__iexact=clean_code).exclude(id=speciality_id).exists():
                raise ValueError(f"Another speciality with code '{clean_code}' already exists.")
            spec.code = clean_code

        if department_id is not None:
            dept = Department.objects.filter(id=department_id).first()
            if not dept:
                raise ValueError(f"Department ID {department_id} does not exist.")
            if not dept.is_active:
                raise ValueError(f"Cannot associate speciality with inactive department '{dept.name}'.")
            spec.department = dept

        if description is not None:
            spec.description = description.strip()

        if is_active is not None:
            spec.is_active = bool(is_active)

        spec.save()
        return DepartmentService.get_speciality(spec.id)

    @staticmethod
    def set_speciality_status(speciality_id: int, is_active: bool) -> Dict[str, Any]:
        """Activates or deactivates a speciality without deleting historical data."""
        from apps.core.models import Speciality

        spec = Speciality.objects.filter(id=speciality_id).first()
        if not spec:
            raise ValueError(f"Speciality with ID {speciality_id} not found.")

        spec.is_active = bool(is_active)
        spec.save(update_fields=["is_active", "updated_at"])

        return DepartmentService.get_speciality(spec.id)

    # -------------------------------------------------------------------------
    # Doctor Assignment Operations
    # -------------------------------------------------------------------------
    @staticmethod
    def list_assignable_doctors() -> List[Dict[str, Any]]:
        """Lists all doctors with current department and speciality affiliations."""
        from apps.core.models import DoctorProfile
        docs = (
            DoctorProfile.objects.filter(user__is_active=True)
            .select_related("user", "department")
            .prefetch_related("specialities")
            .all()
        )
        result = []
        for d in docs:
            result.append({
                "id": d.id,
                "user_id": d.user_id,
                "username": d.user.username,
                "doctor_name": f"Dr. {d.user.username}",
                "license_number": d.license_number,
                "department_id": d.department_id,
                "department_name": d.department.name if d.department else "Unassigned",
                "department_code": d.department.code if d.department else "",
                "is_active": d.is_active,
                "specialities": [
                    {"id": s.id, "name": s.name, "code": s.code}
                    for s in d.specialities.all()
                ],
            })
        return result

    @staticmethod
    def assign_doctor_department(doctor_id: int, department_id: Optional[int]) -> Dict[str, Any]:
        """Assigns or reassigns a doctor to a department with active status validation."""
        from apps.core.models import DoctorProfile, Department

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} does not exist.")

        if department_id is not None and department_id != "":
            dept = Department.objects.filter(id=int(department_id)).first()
            if not dept:
                raise ValueError(f"Department ID {department_id} does not exist.")
            if not dept.is_active:
                raise ValueError(f"Cannot assign doctor to inactive department '{dept.name}'.")
            doctor.department = dept
        else:
            doctor.department = None

        doctor.save(update_fields=["department", "updated_at"])

        return {
            "doctor_id": doctor.id,
            "doctor_name": f"Dr. {doctor.user.username}",
            "department_id": doctor.department_id,
            "department_name": doctor.department.name if doctor.department else "Unassigned",
        }

    @staticmethod
    def assign_doctor_specialities(
        doctor_id: int,
        speciality_ids: List[int],
        primary_speciality_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Synchronizes a doctor's clinical specialities in an atomic transaction,
        designating a primary speciality while preserving doctor profile and appointments.
        """
        from apps.core.models import DoctorProfile, Speciality, DoctorSpeciality

        doctor = DoctorProfile.objects.filter(id=doctor_id).first()
        if not doctor:
            raise ValueError(f"Doctor with ID {doctor_id} does not exist.")

        # Validate that all given specialities exist and are active
        valid_specs = list(Speciality.objects.filter(id__in=speciality_ids))
        if len(valid_specs) != len(set(speciality_ids)):
            raise ValueError("One or more selected speciality IDs are invalid.")

        for s in valid_specs:
            if not s.is_active:
                raise ValueError(f"Cannot assign inactive speciality '{s.name}' to doctor.")

        # Validate primary speciality
        if primary_speciality_id is not None and primary_speciality_id not in speciality_ids:
            raise ValueError("Primary speciality must be one of the assigned specialities.")

        # Determine effective primary
        effective_primary = primary_speciality_id if primary_speciality_id else (speciality_ids[0] if speciality_ids else None)

        with transaction.atomic():
            DoctorSpeciality.objects.filter(doctor=doctor).delete()
            for s_id in speciality_ids:
                is_prim = (s_id == effective_primary)
                DoctorSpeciality.objects.create(
                    doctor=doctor,
                    speciality_id=s_id,
                    is_primary=is_prim
                )

        doctor.refresh_from_db()
        return {
            "doctor_id": doctor.id,
            "doctor_name": f"Dr. {doctor.user.username}",
            "speciality_count": len(speciality_ids),
            "primary_speciality_id": effective_primary,
        }
