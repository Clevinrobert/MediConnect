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
        from apps.core.models import DoctorSpeciality
        mappings = list(
            DoctorSpeciality.objects.filter(doctor=profile, speciality__is_active=True)
            .select_related("speciality")
        )
        specialities = [
            {
                "id": m.speciality.id,
                "name": m.speciality.name,
                "code": m.speciality.code,
                "is_primary": m.is_primary,
            }
            for m in mappings
        ]
        primary_mapping = next((m for m in mappings if m.is_primary), None)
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
            "primary_speciality_id": primary_mapping.speciality_id if primary_mapping else None,
            "primary_speciality_name": primary_mapping.speciality.name if primary_mapping else None,
            "created_at": profile.created_at.isoformat() if profile.created_at else None,
            "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        }

    # -------------------------------------------------------------------------
    # Administrative Doctor Management (Phase 5C)
    # -------------------------------------------------------------------------

    @staticmethod
    def admin_list_doctors(
        query: Optional[str] = None,
        department_id: Optional[int] = None,
        speciality_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        telehealth_only: bool = False,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """Lists hospital doctors for administrator oversight with comprehensive filtering."""
        from apps.core.models import DoctorProfile

        qs = (
            DoctorProfile.objects.all()
            .select_related("user", "department")
            .prefetch_related("specialities")
            .order_by("user__username")
        )

        if query:
            clean_q = query.strip()
            qs = qs.filter(
                Q(user__username__icontains=clean_q)
                | Q(user__email__icontains=clean_q)
                | Q(license_number__icontains=clean_q)
                | Q(qualifications__icontains=clean_q)
                | Q(bio__icontains=clean_q)
            )

        if department_id:
            qs = qs.filter(department_id=department_id)

        if speciality_id:
            qs = qs.filter(specialities__id=speciality_id)

        if is_active is not None:
            qs = qs.filter(is_active=is_active)

        if telehealth_only:
            qs = qs.filter(is_available_for_telehealth=True)

        return [ProfileService._serialize_doctor_profile(d) for d in qs.distinct()[offset:offset + limit]]

    @staticmethod
    def admin_create_doctor(
        username: str,
        email: str,
        password: str,
        license_number: str,
        department_id: Optional[int] = None,
        speciality_ids: Optional[List[int]] = None,
        primary_speciality_id: Optional[int] = None,
        consultation_fee: float = 100.00,
        bio: str = "",
        qualifications: str = "",
        years_of_experience: int = 0,
        is_available_for_telehealth: bool = True,
        is_active: bool = True,
        phone: str = "",
        assigned_by_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Creates a doctor user account and linked DoctorProfile within an atomic transaction."""
        from apps.accounts.models import User, Role, UserRole
        from apps.core.models import DoctorProfile, DoctorSpeciality, Department, Speciality
        from ..permissions.rbac import RoleEnum
        from ..utils.validators import validate_email_format, validate_username_format, validate_password_strength

        clean_username = username.strip()
        clean_email = email.strip().lower()
        clean_license = license_number.strip()

        is_valid_user, user_err = validate_username_format(clean_username)
        if not is_valid_user:
            raise ValueError(f"Invalid username: {user_err}")

        is_valid_email, email_err = validate_email_format(clean_email)
        if not is_valid_email:
            raise ValueError(f"Invalid email: {email_err}")

        is_valid_pwd, pwd_err = validate_password_strength(password)
        if not is_valid_pwd:
            raise ValueError(f"Invalid password: {pwd_err}")

        if not clean_license:
            raise ValueError("Doctor medical license number is mandatory.")

        if User.objects.filter(username__iexact=clean_username).exists():
            raise ValueError(f"A user with username '{clean_username}' already exists.")

        if User.objects.filter(email__iexact=clean_email).exists():
            raise ValueError(f"A user with email '{clean_email}' already exists.")

        if DoctorProfile.objects.filter(license_number__iexact=clean_license).exists():
            raise ValueError(f"Doctor license number '{clean_license}' is already registered.")

        # Department validation
        dept = None
        if department_id:
            dept = Department.objects.filter(id=department_id).first()
            if not dept:
                raise ValueError(f"Department with ID {department_id} does not exist.")
            if not dept.is_active:
                raise ValueError(f"Cannot assign doctor to inactive department '{dept.name}'.")

        # Speciality validation
        clean_spec_ids = list(set(speciality_ids or []))
        if clean_spec_ids:
            specs = Speciality.objects.filter(id__in=clean_spec_ids)
            if specs.count() != len(clean_spec_ids):
                raise ValueError("One or more selected specialities do not exist.")
            inactive_specs = [s.name for s in specs if not s.is_active]
            if inactive_specs:
                raise ValueError(f"Cannot assign inactive speciality: {', '.join(inactive_specs)}")

        if primary_speciality_id:
            if primary_speciality_id not in clean_spec_ids:
                raise ValueError("Primary speciality must be included in the assigned specialities list.")

        with transaction.atomic():
            # 1. Create User
            user = User(
                username=clean_username,
                email=clean_email,
                phone=phone.strip() if phone else "",
                is_active=is_active,
                is_verified=True,
            )
            user.set_password(password)
            user.save()

            # 2. Assign DOCTOR role
            doc_role = Role.objects.filter(role_name=RoleEnum.DOCTOR.value).first()
            assigned_by_user = User.objects.filter(id=assigned_by_id).first() if assigned_by_id else None
            if doc_role:
                UserRole.objects.create(user=user, role=doc_role, assigned_by=assigned_by_user)

            # 3. Create DoctorProfile
            profile = DoctorProfile.objects.create(
                user=user,
                department=dept,
                license_number=clean_license,
                consultation_fee=max(0.0, float(consultation_fee)),
                bio=bio.strip(),
                qualifications=qualifications.strip(),
                years_of_experience=max(0, int(years_of_experience)),
                is_available_for_telehealth=is_available_for_telehealth,
                is_active=is_active,
            )

            # 4. Create DoctorSpeciality mappings
            for spec_id in clean_spec_ids:
                is_prim = (spec_id == primary_speciality_id) or (len(clean_spec_ids) == 1)
                DoctorSpeciality.objects.create(
                    doctor=profile,
                    speciality_id=spec_id,
                    is_primary=is_prim
                )

        profile.refresh_from_db()
        return ProfileService._serialize_doctor_profile(profile)

    @staticmethod
    def admin_update_doctor(
        doctor_id: int,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        license_number: Optional[str] = None,
        department_id: Optional[int] = None,
        speciality_ids: Optional[List[int]] = None,
        primary_speciality_id: Optional[int] = None,
        consultation_fee: Optional[float] = None,
        bio: Optional[str] = None,
        qualifications: Optional[str] = None,
        years_of_experience: Optional[int] = None,
        is_available_for_telehealth: Optional[bool] = None,
        is_active: Optional[bool] = None
    ) -> Dict[str, Any]:
        """Updates doctor credentials, department, and specialities under administrative control."""
        from apps.accounts.models import User
        from apps.core.models import DoctorProfile, DoctorSpeciality, Department, Speciality
        from ..utils.validators import validate_email_format

        profile = DoctorProfile.objects.select_related("user").filter(id=doctor_id).first()
        if not profile:
            raise ValueError(f"Doctor profile with ID {doctor_id} not found.")

        with transaction.atomic():
            user = profile.user

            if email is not None:
                clean_email = email.strip().lower()
                is_valid_email, email_err = validate_email_format(clean_email)
                if not is_valid_email:
                    raise ValueError(f"Invalid email: {email_err}")
                if User.objects.filter(email__iexact=clean_email).exclude(id=user.id).exists():
                    raise ValueError(f"A user with email '{clean_email}' already exists.")
                user.email = clean_email

            if phone is not None:
                user.phone = phone.strip()

            if is_active is not None:
                user.is_active = is_active
                profile.is_active = is_active

            user.save()

            if license_number is not None:
                clean_license = license_number.strip()
                if not clean_license:
                    raise ValueError("Doctor license number cannot be blank.")
                if DoctorProfile.objects.filter(license_number__iexact=clean_license).exclude(id=profile.id).exists():
                    raise ValueError(f"Doctor license number '{clean_license}' is already registered.")
                profile.license_number = clean_license

            if department_id is not None:
                if department_id == 0 or department_id is None:
                    profile.department = None
                else:
                    dept = Department.objects.filter(id=department_id).first()
                    if not dept:
                        raise ValueError(f"Department with ID {department_id} does not exist.")
                    if not dept.is_active:
                        raise ValueError(f"Cannot assign doctor to inactive department '{dept.name}'.")
                    profile.department = dept

            if consultation_fee is not None:
                profile.consultation_fee = max(0.0, float(consultation_fee))
            if bio is not None:
                profile.bio = bio.strip()
            if qualifications is not None:
                profile.qualifications = qualifications.strip()
            if years_of_experience is not None:
                profile.years_of_experience = max(0, int(years_of_experience))
            if is_available_for_telehealth is not None:
                profile.is_available_for_telehealth = bool(is_available_for_telehealth)

            profile.save()

            # Synchronize specialities
            if speciality_ids is not None:
                clean_spec_ids = list(set(speciality_ids))
                if clean_spec_ids:
                    specs = Speciality.objects.filter(id__in=clean_spec_ids)
                    if specs.count() != len(clean_spec_ids):
                        raise ValueError("One or more selected specialities do not exist.")
                    inactive_specs = [s.name for s in specs if not s.is_active]
                    if inactive_specs:
                        raise ValueError(f"Cannot assign inactive speciality: {', '.join(inactive_specs)}")

                if primary_speciality_id and primary_speciality_id not in clean_spec_ids:
                    raise ValueError("Primary speciality must be included in the assigned specialities list.")

                DoctorSpeciality.objects.filter(doctor=profile).delete()
                for spec_id in clean_spec_ids:
                    is_prim = (spec_id == primary_speciality_id) or (len(clean_spec_ids) == 1)
                    DoctorSpeciality.objects.create(
                        doctor=profile,
                        speciality_id=spec_id,
                        is_primary=is_prim
                    )

        profile.refresh_from_db()
        return ProfileService._serialize_doctor_profile(profile)

    @staticmethod
    def toggle_doctor_status(doctor_id: int, is_active: bool) -> Dict[str, Any]:
        """Toggles doctor active status and synchronizes linked user account."""
        return ProfileService.admin_update_doctor(
            doctor_id=doctor_id,
            is_active=is_active
        )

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

