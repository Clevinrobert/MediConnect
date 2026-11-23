"""
Patient Service
Business operations for patient demographics and confidential baseline health summaries.
"""

from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy import select, or_, func
from sqlalchemy.orm import Session
from ..models import PatientProfile


class PatientService:
    """Operations for patient profiles and demographics."""

    @staticmethod
    def get_patient_by_user_id(db: Session, user_id: int) -> Optional[PatientProfile]:
        """Retrieves patient profile by cross-service user_id."""
        stmt = select(PatientProfile).where(PatientProfile.user_id == user_id)
        return db.scalar(stmt)

    @staticmethod
    def get_patient_by_id(db: Session, patient_id: int) -> Optional[PatientProfile]:
        """Retrieves patient profile by primary key ID."""
        return db.get(PatientProfile, patient_id)

    @staticmethod
    def get_or_create_patient_profile(db: Session, user_id: int) -> PatientProfile:
        """Gets or auto-initializes patient profile for an authenticated user."""
        profile = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user_id))
        if not profile:
            profile = PatientProfile(
                user_id=user_id,
                gender="",
                blood_group="UNKNOWN",
                emergency_contact_name="",
                emergency_contact_phone="",
                address="",
                medical_history_summary=""
            )
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    @staticmethod
    def create_patient_profile(db: Session, user_id: int, **kwargs) -> PatientProfile:
        """Creates a new patient profile with unique user_id verification."""
        existing = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user_id))
        if existing:
            raise ValueError(f"Patient profile already exists for user_id {user_id}.")

        profile = PatientProfile(
            user_id=user_id,
            date_of_birth=kwargs.get("date_of_birth"),
            gender=(kwargs.get("gender") or "").upper(),
            blood_group=(kwargs.get("blood_group") or "UNKNOWN").upper(),
            emergency_contact_name=(kwargs.get("emergency_contact_name") or "").strip(),
            emergency_contact_phone=(kwargs.get("emergency_contact_phone") or "").strip(),
            address=(kwargs.get("address") or "").strip(),
            medical_history_summary=(kwargs.get("medical_history_summary") or "").strip()
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def update_patient_profile(db: Session, user_id: int, **kwargs) -> PatientProfile:
        """Updates patient demographic and medical summary details."""
        profile = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user_id))
        if not profile:
            profile = PatientProfile(user_id=user_id)
            db.add(profile)

        if "date_of_birth" in kwargs:
            profile.date_of_birth = kwargs["date_of_birth"]
        if "gender" in kwargs and kwargs["gender"] is not None:
            profile.gender = kwargs["gender"].strip().upper()
        if "blood_group" in kwargs and kwargs["blood_group"] is not None:
            profile.blood_group = kwargs["blood_group"].strip().upper()
        if "emergency_contact_name" in kwargs and kwargs["emergency_contact_name"] is not None:
            profile.emergency_contact_name = kwargs["emergency_contact_name"].strip()
        if "emergency_contact_phone" in kwargs and kwargs["emergency_contact_phone"] is not None:
            profile.emergency_contact_phone = kwargs["emergency_contact_phone"].strip()
        if "address" in kwargs and kwargs["address"] is not None:
            profile.address = kwargs["address"].strip()
        if "medical_history_summary" in kwargs and kwargs["medical_history_summary"] is not None:
            profile.medical_history_summary = kwargs["medical_history_summary"].strip()

        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def list_patients(
        db: Session,
        query: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Tuple[List[PatientProfile], int]:
        """Lists patient profiles with pagination and search."""
        stmt = select(PatientProfile)
        count_stmt = select(func.count(PatientProfile.id))

        if query:
            term = f"%{query.strip()}%"
            filter_clause = or_(
                PatientProfile.emergency_contact_name.ilike(term),
                PatientProfile.emergency_contact_phone.ilike(term),
                PatientProfile.address.ilike(term)
            )
            stmt = stmt.where(filter_clause)
            count_stmt = count_stmt.where(filter_clause)

        total = db.scalar(count_stmt) or 0
        offset = (page - 1) * page_size
        items = list(db.scalars(stmt.order_by(PatientProfile.id.desc()).offset(offset).limit(page_size)).all())
        return items, total
