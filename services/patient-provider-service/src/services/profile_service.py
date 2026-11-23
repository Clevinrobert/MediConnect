"""
Profile Service
Business operations for Receptionist and Hospital Administrator profiles.
"""

from typing import Optional, Dict, Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import ReceptionistProfile, AdminProfile


class ProfileService:
    """Operations for Receptionist and Administrator staff profiles."""

    # -------------------------------------------------------------------------
    # Receptionist Profile
    # -------------------------------------------------------------------------
    @staticmethod
    def get_receptionist_by_user_id(db: Session, user_id: int) -> Optional[ReceptionistProfile]:
        """Retrieves receptionist profile by user_id."""
        return db.scalar(select(ReceptionistProfile).where(ReceptionistProfile.user_id == user_id))

    @staticmethod
    def get_receptionist_by_id(db: Session, receptionist_id: int) -> Optional[ReceptionistProfile]:
        """Retrieves receptionist profile by primary key ID."""
        return db.get(ReceptionistProfile, receptionist_id)

    @staticmethod
    def create_receptionist_profile(
        db: Session,
        user_id: int,
        staff_id: str,
        desk_location: str = "",
        shift_details: str = ""
    ) -> ReceptionistProfile:
        """Provisions a receptionist profile."""
        clean_staff_id = staff_id.strip().upper()

        if db.scalar(select(ReceptionistProfile).where(ReceptionistProfile.user_id == user_id)):
            raise ValueError(f"Receptionist profile already exists for user_id {user_id}.")

        if db.scalar(select(ReceptionistProfile).where(ReceptionistProfile.staff_id == clean_staff_id)):
            raise ValueError(f"Staff ID '{clean_staff_id}' is already registered.")

        profile = ReceptionistProfile(
            user_id=user_id,
            staff_id=clean_staff_id,
            desk_location=desk_location.strip(),
            shift_details=shift_details.strip()
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def update_receptionist_profile(db: Session, receptionist_id: int, **kwargs) -> ReceptionistProfile:
        """Updates receptionist profile details."""
        profile = db.get(ReceptionistProfile, receptionist_id)
        if not profile:
            raise ValueError(f"Receptionist profile with ID {receptionist_id} not found.")

        if "desk_location" in kwargs and kwargs["desk_location"] is not None:
            profile.desk_location = kwargs["desk_location"].strip()
        if "shift_details" in kwargs and kwargs["shift_details"] is not None:
            profile.shift_details = kwargs["shift_details"].strip()

        db.commit()
        db.refresh(profile)
        return profile

    # -------------------------------------------------------------------------
    # Administrator Profile
    # -------------------------------------------------------------------------
    @staticmethod
    def get_admin_by_user_id(db: Session, user_id: int) -> Optional[AdminProfile]:
        """Retrieves administrator profile by user_id."""
        return db.scalar(select(AdminProfile).where(AdminProfile.user_id == user_id))

    @staticmethod
    def get_admin_by_id(db: Session, admin_id: int) -> Optional[AdminProfile]:
        """Retrieves administrator profile by primary key ID."""
        return db.get(AdminProfile, admin_id)

    @staticmethod
    def create_admin_profile(
        db: Session,
        user_id: int,
        employee_id: str,
        department_access: str = "GLOBAL",
        office_location: str = "Executive Suite 100",
        is_master_admin: bool = True
    ) -> AdminProfile:
        """Provisions an administrator profile."""
        clean_emp_id = employee_id.strip().upper()

        if db.scalar(select(AdminProfile).where(AdminProfile.user_id == user_id)):
            raise ValueError(f"Administrator profile already exists for user_id {user_id}.")

        if db.scalar(select(AdminProfile).where(AdminProfile.employee_id == clean_emp_id)):
            raise ValueError(f"Employee ID '{clean_emp_id}' is already registered.")

        profile = AdminProfile(
            user_id=user_id,
            employee_id=clean_emp_id,
            department_access=department_access.strip(),
            office_location=office_location.strip(),
            is_master_admin=is_master_admin
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def update_admin_profile(db: Session, admin_id: int, **kwargs) -> AdminProfile:
        """Updates administrator profile details."""
        profile = db.get(AdminProfile, admin_id)
        if not profile:
            raise ValueError(f"Administrator profile with ID {admin_id} not found.")

        if "department_access" in kwargs and kwargs["department_access"] is not None:
            profile.department_access = kwargs["department_access"].strip()
        if "office_location" in kwargs and kwargs["office_location"] is not None:
            profile.office_location = kwargs["office_location"].strip()
        if "is_master_admin" in kwargs and kwargs["is_master_admin"] is not None:
            profile.is_master_admin = kwargs["is_master_admin"]

        db.commit()
        db.refresh(profile)
        return profile
