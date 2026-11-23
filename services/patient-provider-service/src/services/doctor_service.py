"""
Doctor Service
Business operations for doctor profiles, clinical credentials, directory search, and speciality mappings.
"""

from decimal import Decimal
from typing import Optional, List, Dict, Any
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, selectinload
from ..models import DoctorProfile, DoctorSpeciality, Speciality, Department


class DoctorService:
    """Operations for doctor credentials and directory."""

    @staticmethod
    def _format_doctor(doc: DoctorProfile) -> Dict[str, Any]:
        """Serializes DoctorProfile with department and specialities."""
        specialities = []
        for mapping in doc.speciality_mappings:
            if mapping.speciality:
                specialities.append({
                    "speciality_id": mapping.speciality.id,
                    "name": mapping.speciality.name,
                    "code": mapping.speciality.code,
                    "is_primary": mapping.is_primary
                })

        return {
            "id": doc.id,
            "user_id": doc.user_id,
            "department_id": doc.department_id,
            "department_name": doc.department.name if doc.department else None,
            "department_code": doc.department.code if doc.department else None,
            "license_number": doc.license_number,
            "consultation_fee": doc.consultation_fee,
            "bio": doc.bio,
            "qualifications": doc.qualifications,
            "years_of_experience": doc.years_of_experience,
            "is_available_for_telehealth": doc.is_available_for_telehealth,
            "is_active": doc.is_active,
            "specialities": specialities,
            "created_at": doc.created_at,
            "updated_at": doc.updated_at
        }

    @staticmethod
    def search_doctors(
        db: Session,
        query: Optional[str] = None,
        department_id: Optional[int] = None,
        speciality_id: Optional[int] = None,
        telehealth_only: bool = False,
        is_active: Optional[bool] = True
    ) -> List[Dict[str, Any]]:
        """Searches doctors matching clinical criteria."""
        stmt = (
            select(DoctorProfile)
            .options(
                selectinload(DoctorProfile.department),
                selectinload(DoctorProfile.speciality_mappings).selectinload(DoctorSpeciality.speciality)
            )
        )

        if is_active is not None:
            stmt = stmt.where(DoctorProfile.is_active == is_active)

        if telehealth_only:
            stmt = stmt.where(DoctorProfile.is_available_for_telehealth == True)

        if department_id is not None:
            stmt = stmt.where(DoctorProfile.department_id == department_id)

        if speciality_id is not None:
            stmt = stmt.join(DoctorProfile.speciality_mappings).where(
                DoctorSpeciality.speciality_id == speciality_id
            )

        if query:
            term = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    DoctorProfile.license_number.ilike(term),
                    DoctorProfile.qualifications.ilike(term),
                    DoctorProfile.bio.ilike(term)
                )
            )

        doctors = db.scalars(stmt.distinct()).all()
        return [DoctorService._format_doctor(d) for d in doctors]

    @staticmethod
    def get_doctor_by_id(db: Session, doctor_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves doctor details by primary key."""
        stmt = (
            select(DoctorProfile)
            .where(DoctorProfile.id == doctor_id)
            .options(
                selectinload(DoctorProfile.department),
                selectinload(DoctorProfile.speciality_mappings).selectinload(DoctorSpeciality.speciality)
            )
        )
        doc = db.scalar(stmt)
        if not doc:
            return None
        return DoctorService._format_doctor(doc)

    @staticmethod
    def get_doctor_by_user_id(db: Session, user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves doctor profile by cross-service user_id."""
        stmt = (
            select(DoctorProfile)
            .where(DoctorProfile.user_id == user_id)
            .options(
                selectinload(DoctorProfile.department),
                selectinload(DoctorProfile.speciality_mappings).selectinload(DoctorSpeciality.speciality)
            )
        )
        doc = db.scalar(stmt)
        if not doc:
            return None
        return DoctorService._format_doctor(doc)

    @staticmethod
    def create_doctor(
        db: Session,
        user_id: int,
        license_number: str,
        department_id: Optional[int] = None,
        consultation_fee: Decimal = Decimal("0.00"),
        bio: str = "",
        qualifications: str = "",
        years_of_experience: int = 0,
        is_available_for_telehealth: bool = True,
        is_active: bool = True,
        speciality_ids: Optional[List[int]] = None,
        primary_speciality_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Provisions a new doctor profile."""
        clean_license = license_number.strip().upper()

        if db.scalar(select(DoctorProfile).where(DoctorProfile.user_id == user_id)):
            raise ValueError(f"Doctor profile already exists for user_id {user_id}.")

        if db.scalar(select(DoctorProfile).where(DoctorProfile.license_number == clean_license)):
            raise ValueError(f"Doctor license '{clean_license}' is already registered.")

        if department_id:
            dept = db.get(Department, department_id)
            if not dept:
                raise ValueError(f"Department with ID {department_id} not found.")

        doc = DoctorProfile(
            user_id=user_id,
            license_number=clean_license,
            department_id=department_id,
            consultation_fee=consultation_fee,
            bio=bio.strip(),
            qualifications=qualifications.strip(),
            years_of_experience=years_of_experience,
            is_available_for_telehealth=is_available_for_telehealth,
            is_active=is_active
        )
        db.add(doc)
        db.flush()

        if speciality_ids:
            for spec_id in set(speciality_ids):
                spec = db.get(Speciality, spec_id)
                if spec:
                    mapping = DoctorSpeciality(
                        doctor_id=doc.id,
                        speciality_id=spec_id,
                        is_primary=(spec_id == primary_speciality_id)
                    )
                    db.add(mapping)

        db.commit()
        return DoctorService.get_doctor_by_id(db, doc.id)

    @staticmethod
    def update_doctor(db: Session, doctor_id: int, **kwargs) -> Dict[str, Any]:
        """Updates doctor profile details."""
        doc = db.get(DoctorProfile, doctor_id)
        if not doc:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        if "department_id" in kwargs:
            dept_id = kwargs["department_id"]
            if dept_id is not None:
                dept = db.get(Department, dept_id)
                if not dept:
                    raise ValueError(f"Department with ID {dept_id} not found.")
            doc.department_id = dept_id

        if "consultation_fee" in kwargs and kwargs["consultation_fee"] is not None:
            doc.consultation_fee = kwargs["consultation_fee"]

        if "bio" in kwargs and kwargs["bio"] is not None:
            doc.bio = kwargs["bio"].strip()

        if "qualifications" in kwargs and kwargs["qualifications"] is not None:
            doc.qualifications = kwargs["qualifications"].strip()

        if "years_of_experience" in kwargs and kwargs["years_of_experience"] is not None:
            doc.years_of_experience = kwargs["years_of_experience"]

        if "is_available_for_telehealth" in kwargs and kwargs["is_available_for_telehealth"] is not None:
            doc.is_available_for_telehealth = kwargs["is_available_for_telehealth"]

        if "is_active" in kwargs and kwargs["is_active"] is not None:
            doc.is_active = kwargs["is_active"]

        db.commit()
        return DoctorService.get_doctor_by_id(db, doc.id)

    @staticmethod
    def assign_specialities(
        db: Session,
        doctor_id: int,
        speciality_ids: List[int],
        primary_speciality_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Assigns clinical specialities to a doctor."""
        doc = db.get(DoctorProfile, doctor_id)
        if not doc:
            raise ValueError(f"Doctor with ID {doctor_id} not found.")

        # Clear existing mappings and flush delete before re-inserting
        existing_mappings = db.scalars(
            select(DoctorSpeciality).where(DoctorSpeciality.doctor_id == doctor_id)
        ).all()
        for m in existing_mappings:
            db.delete(m)
        db.flush()

        for spec_id in set(speciality_ids):
            spec = db.get(Speciality, spec_id)
            if not spec:
                raise ValueError(f"Speciality with ID {spec_id} not found.")
            mapping = DoctorSpeciality(
                doctor_id=doctor_id,
                speciality_id=spec_id,
                is_primary=(spec_id == primary_speciality_id)
            )
            db.add(mapping)

        db.commit()
        return DoctorService.get_doctor_by_id(db, doctor_id)
