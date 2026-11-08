"""
Profile Service
Shared business logic for Patient, Doctor, and Receptionist profiles.
Enforces role-based data integrity and profile lifecycle management.
"""

from typing import Optional, Dict, Any, List
from django.db import transaction
from django.db.models import Q


class ProfileService:
    """Centralized operations for user role profiles."""

    # -------------------------------------------------------------------------
    # Patient Profile
    # -------------------------------------------------------------------------
    @staticmethod
    def get_or_create_patient_profile(user_id: int) -> Dict[str, Any]:
        """Gets or auto-initializes the patient profile for an authenticated user."""
        from apps.accounts.models import User
        from apps.core.models import PatientProfile

        user = User.objects.filter(id=user_id).first()
        if not user:
            raise ValueError(f"User with ID {user_id} does not exist.")

        profile, _ = PatientProfile.objects.get_or_create(user=user)
        return ProfileService._serialize_patient_profile(profile)

    @staticmethod
    def update_patient_profile(user_id: int, **data) -> Dict[str, Any]:
        """Updates patient demographic and baseline health details."""
        from apps.core.models import PatientProfile
        profile, _ = PatientProfile.objects.get_or_create(user_id=user_id)

        if "date_of_birth" in data and data["date_of_birth"]:
            profile.date_of_birth = data["date_of_birth"]
        if "gender" in data and data["gender"]:
            profile.gender = data["gender"].upper()
        if "blood_group" in data and data["blood_group"]:
            profile.blood_group = data["blood_group"].upper()
        if "emergency_contact_name" in data:
            profile.emergency_contact_name = data["emergency_contact_name"].strip()
        if "emergency_contact_phone" in data:
            profile.emergency_contact_phone = data["emergency_contact_phone"].strip()
        if "address" in data:
            profile.address = data["address"].strip()
        if "medical_history_summary" in data:
            profile.medical_history_summary = data["medical_history_summary"].strip()

        # Update contact phone on user model if provided
        if "phone" in data and data["phone"]:
            profile.user.phone = data["phone"].strip()
            profile.user.save(update_fields=["phone", "updated_at"])

        profile.save()
        return ProfileService._serialize_patient_profile(profile)

    @staticmethod
    def _serialize_patient_profile(profile) -> Dict[str, Any]:
        return {
            "id": profile.id,
            "user_id": profile.user.id,
            "username": profile.user.username,
            "email": profile.user.email,
            "phone": profile.user.phone or "",
            "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
            "gender": profile.gender,
            "blood_group": profile.blood_group,
            "emergency_contact_name": profile.emergency_contact_name,
            "emergency_contact_phone": profile.emergency_contact_phone,
            "address": profile.address,
            "medical_history_summary": profile.medical_history_summary,
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
            "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        }

    # -------------------------------------------------------------------------
    # Doctor Profile
    # -------------------------------------------------------------------------
    @staticmethod
    def get_doctor_profile_by_user_id(user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves doctor profile for a specific authenticated doctor."""
        from apps.core.models import DoctorProfile
        profile = (
            DoctorProfile.objects.filter(user_id=user_id)
            .select_related("user", "department")
            .prefetch_related("specialities")
            .first()
        )
        if not profile:
            return None
        return ProfileService._serialize_doctor_profile(profile)

    @staticmethod
    def get_doctor_profile_by_id(doctor_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves public doctor profile by DoctorProfile.id."""
        from apps.core.models import DoctorProfile
        profile = (
            DoctorProfile.objects.filter(id=doctor_id)
            .select_related("user", "department")
            .prefetch_related("specialities")
            .first()
        )
        if not profile:
            return None
        return ProfileService._serialize_doctor_profile(profile)

    @staticmethod
    def get_or_create_doctor_profile(user_id: int, default_license: str = "") -> Dict[str, Any]:
        """Gets or initializes a doctor profile."""
        from apps.accounts.models import User
        from apps.core.models import DoctorProfile

        user = User.objects.filter(id=user_id).first()
        if not user:
            raise ValueError(f"User with ID {user_id} does not exist.")

        license_no = default_license or f"DOC-LIC-{user.id:04d}"
        profile, _ = DoctorProfile.objects.get_or_create(
            user=user,
            defaults={"license_number": license_no}
        )
        return ProfileService._serialize_doctor_profile(profile)

    @staticmethod
    def update_doctor_profile(user_id: int, **data) -> Dict[str, Any]:
        """Updates doctor credentials, clinical bio, fee, and specialities."""
        from apps.core.models import DoctorProfile, DoctorSpeciality, Speciality
        profile, _ = DoctorProfile.objects.get_or_create(
            user_id=user_id,
            defaults={"license_number": f"DOC-LIC-{user_id:04d}"}
        )

        if "license_number" in data and data["license_number"]:
            profile.license_number = data["license_number"].strip()
        if "consultation_fee" in data and data["consultation_fee"] is not None:
            profile.consultation_fee = data["consultation_fee"]
        if "bio" in data:
            profile.bio = data["bio"].strip()
        if "qualifications" in data:
            profile.qualifications = data["qualifications"].strip()
        if "years_of_experience" in data and data["years_of_experience"] is not None:
            profile.years_of_experience = int(data["years_of_experience"])
        if "is_available_for_telehealth" in data and data["is_available_for_telehealth"] is not None:
            profile.is_available_for_telehealth = bool(data["is_available_for_telehealth"])
        if "is_active" in data and data["is_active"] is not None:
            profile.is_active = bool(data["is_active"])
        if "department_id" in data:
            profile.department_id = data["department_id"]

        profile.save()

        # Update speciality mappings if provided
        if "speciality_ids" in data and isinstance(data["speciality_ids"], list):
            DoctorSpeciality.objects.filter(doctor=profile).delete()
            for spec_id in data["speciality_ids"]:
                if Speciality.objects.filter(id=spec_id).exists():
                    DoctorSpeciality.objects.create(doctor=profile, speciality_id=spec_id)

        # Refresh
        profile.refresh_from_db()
        return ProfileService._serialize_doctor_profile(profile)

    @staticmethod
    def search_doctors(
        query: Optional[str] = None,
        department_id: Optional[int] = None,
        speciality_id: Optional[int] = None,
        telehealth_only: bool = False
    ) -> List[Dict[str, Any]]:
        """Searches active doctors with filtering for patient directory and scheduling."""
        from apps.core.models import DoctorProfile
        qs = (
            DoctorProfile.objects.filter(is_active=True, user__is_active=True)
            .filter(Q(department__isnull=True) | Q(department__is_active=True))
            .select_related("user", "department")
            .prefetch_related("specialities")
        )

        if query:
            clean_q = query.strip()
            qs = qs.filter(
                Q(user__username__icontains=clean_q)
                | Q(bio__icontains=clean_q)
                | Q(qualifications__icontains=clean_q)
            )

        if department_id:
            qs = qs.filter(department_id=department_id, department__is_active=True)

        if speciality_id:
            qs = qs.filter(specialities__id=speciality_id, specialities__is_active=True)

        if telehealth_only:
            qs = qs.filter(is_available_for_telehealth=True)

        return [ProfileService._serialize_doctor_profile(p) for p in qs.distinct()]

    @staticmethod
    def _serialize_doctor_profile(profile) -> Dict[str, Any]:
        specialities = [
            {
                "id": s.id,
                "name": s.name,
                "code": s.code,
            }
            for s in profile.specialities.filter(is_active=True)
        ]
        return {
            "id": profile.id,
            "user_id": profile.user.id,
            "username": profile.user.username,
            "email": profile.user.email,
            "phone": profile.user.phone or "",
            "department_id": profile.department_id,
            "department_name": profile.department.name if profile.department else "General Practice",
            "department_code": profile.department.code if profile.department else "GEN",
            "license_number": profile.license_number,
            "consultation_fee": float(profile.consultation_fee),
            "bio": profile.bio,
            "qualifications": profile.qualifications,
            "years_of_experience": profile.years_of_experience,
            "is_available_for_telehealth": profile.is_available_for_telehealth,
            "is_active": profile.is_active,
            "specialities": specialities,
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
            "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        }

    # -------------------------------------------------------------------------
    # Receptionist Profile
    # -------------------------------------------------------------------------
    @staticmethod
    def get_or_create_receptionist_profile(user_id: int) -> Dict[str, Any]:
        """Gets or initializes the receptionist profile."""
        from apps.accounts.models import User
        from apps.core.models import ReceptionistProfile

        user = User.objects.filter(id=user_id).first()
        if not user:
            raise ValueError(f"User with ID {user_id} does not exist.")

        profile, _ = ReceptionistProfile.objects.get_or_create(
            user=user,
            defaults={"staff_id": f"REC-STAFF-{user.id:04d}"}
        )
        return {
            "id": profile.id,
            "user_id": profile.user.id,
            "username": profile.user.username,
            "email": profile.user.email,
            "staff_id": profile.staff_id,
            "desk_location": profile.desk_location,
            "shift_details": profile.shift_details,
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
        }

