"""
Seed Phase 2 Data Command
Idempotently provisions core hospital departments, specialities, demo accounts
(admin, dr_smith, patient_john, receptionist_mary), and attaches initial profiles.
"""

from django.core.management.base import BaseCommand
from apps.accounts.models import User, Role, UserRole
from apps.core.models import (
    Department,
    Speciality,
    PatientProfile,
    DoctorProfile,
    DoctorSpeciality,
    ReceptionistProfile,
    AdminProfile,
)


class Command(BaseCommand):
    help = "Seed initial hospital departments, specialities, and demo account profiles."

    def handle(self, *args, **options):
        self.stdout.write("Provisioning MediConnect clinical departments...")

        # 1. Ensure Roles
        roles_data = [
            ("PATIENT", "Hospital patient seeking appointments and telehealth consultations"),
            ("DOCTOR", "Medical professional conducting appointments and telehealth sessions"),
            ("ADMIN", "Hospital system administrator with global operational authority"),
            ("RECEPTIONIST", "Front-desk personnel handling patient check-in and basic scheduling"),
        ]
        role_objs = {}
        for r_name, r_desc in roles_data:
            r_obj, _ = Role.objects.get_or_create(role_name=r_name, defaults={"description": r_desc})
            role_objs[r_name] = r_obj

        # 2. Ensure Demo Users
        demo_users = [
            ("admin", "admin@mediconnect.org", "AdminPassword123!", "ADMIN", True, True),
            ("dr_smith", "dr_smith@mediconnect.org", "DoctorPassword123!", "DOCTOR", True, False),
            ("patient_john", "patient_john@mediconnect.org", "PatientPassword123!", "PATIENT", False, False),
            ("receptionist_mary", "receptionist_mary@mediconnect.org", "ReceptionistPass123!", "RECEPTIONIST", False, False),
        ]
        users = {}
        for uname, uemail, upass, urole, is_staff, is_super in demo_users:
            user = User.objects.filter(username=uname).first()
            if not user:
                user = User.objects.create_user(
                    username=uname,
                    email=uemail,
                    password=upass,
                    is_staff=is_staff,
                    is_superuser=is_super,
                    is_verified=True,
                    is_active=True
                )
                self.stdout.write(self.style.SUCCESS(f"  [+] Created user: {uname}"))
            users[uname] = user
            UserRole.objects.get_or_create(user=user, role=role_objs[urole])

        # 3. Provision Departments
        dept_data = [
            ("Cardiology", "CARDIO", "Diagnosis and treatment of heart and vascular disorders."),
            ("Neurology", "NEURO", "Disorders of the nervous system, brain, and spine."),
            ("Pediatrics", "PED", "Comprehensive healthcare for infants, children, and adolescents."),
            ("Orthopedics", "ORTHO", "Treatment of musculoskeletal system disorders, bones, and joints."),
            ("General Medicine", "GENMED", "Primary care, adult preventive health, and acute illness treatment."),
        ]

        departments = {}
        for name, code, desc in dept_data:
            dept, created = Department.objects.get_or_create(
                code=code,
                defaults={"name": name, "description": desc, "is_active": True}
            )
            departments[code] = dept
            if created:
                self.stdout.write(self.style.SUCCESS(f"  [+] Department created: {name} ({code})"))
            else:
                self.stdout.write(self.style.WARNING(f"  [=] Department exists: {name} ({code})"))

        # 4. Provision Specialities
        self.stdout.write("Provisioning clinical specialities...")
        spec_data = [
            ("Interventional Cardiology", "CARDIO_INT", "CARDIO", "Catheter-based treatment of structural heart diseases."),
            ("Pediatric Cardiology", "CARDIO_PED", "CARDIO", "Heart disease care in children and newborns."),
            ("General Neurology", "NEURO_GEN", "NEURO", "Consultative care for chronic neurological disorders."),
            ("Neurosurgery", "NEURO_SURG", "NEURO", "Surgical care of brain and spinal conditions."),
            ("General Pediatrics", "PED_GEN", "PED", "Well-child exams and childhood infections."),
            ("Neonatology", "PED_NEO", "PED", "Intensive care for premature and ill newborns."),
            ("Sports Medicine", "ORTHO_SPORT", "ORTHO", "Athletic injury rehabilitation and arthroscopy."),
            ("Internal Medicine", "GENMED_INT", "GENMED", "Long-term comprehensive adult healthcare."),
        ]

        specialities = {}
        for name, code, dept_code, desc in spec_data:
            dept = departments.get(dept_code)
            if dept:
                spec, created = Speciality.objects.get_or_create(
                    code=code,
                    defaults={"name": name, "department": dept, "description": desc, "is_active": True}
                )
                specialities[code] = spec
                if created:
                    self.stdout.write(self.style.SUCCESS(f"  [+] Speciality created: {name}"))

        # 5. Link demo doctor `dr_smith` to Cardiology
        dr_user = users.get("dr_smith")
        if dr_user:
            doc_profile, created = DoctorProfile.objects.get_or_create(
                user=dr_user,
                defaults={
                    "department": departments.get("CARDIO"),
                    "license_number": "MED-CARDIO-8821",
                    "consultation_fee": 120.00,
                    "qualifications": "MD (Cardiology), FACC",
                    "years_of_experience": 14,
                    "bio": "Senior Consultant Cardiologist specializing in preventive heart health and adult echocardiography.",
                    "is_available_for_telehealth": True,
                    "is_active": True,
                }
            )
            # Assign primary speciality
            cardio_int = specialities.get("CARDIO_INT")
            if cardio_int:
                DoctorSpeciality.objects.get_or_create(
                    doctor=doc_profile,
                    speciality=cardio_int,
                    defaults={"is_primary": True}
                )
            self.stdout.write(self.style.SUCCESS("  [+] Configured DoctorProfile for dr_smith."))

        # 6. Link demo patient `patient_john`
        patient_user = users.get("patient_john")
        if patient_user:
            PatientProfile.objects.get_or_create(
                user=patient_user,
                defaults={
                    "gender": "MALE",
                    "blood_group": "O+",
                    "emergency_contact_name": "Sarah Doe",
                    "emergency_contact_phone": "+1-555-0199",
                    "address": "742 Evergreen Terrace, Springfield",
                    "medical_history_summary": "Mild seasonal allergies. No known drug allergies.",
                }
            )
            self.stdout.write(self.style.SUCCESS("  [+] Configured PatientProfile for patient_john."))

        # 7. Link demo receptionist `receptionist_mary`
        rec_user = users.get("receptionist_mary")
        if rec_user:
            ReceptionistProfile.objects.get_or_create(
                user=rec_user,
                defaults={
                    "staff_id": "REC-FRONT-101",
                    "desk_location": "Main Lobby, Desk A",
                    "shift_details": "Morning Shift (08:00 - 16:00)",
                }
            )
            self.stdout.write(self.style.SUCCESS("  [+] Configured ReceptionistProfile for receptionist_mary."))

        # 8. Link demo administrator `admin`
        admin_user = users.get("admin")
        if admin_user:
            AdminProfile.objects.get_or_create(
                user=admin_user,
                defaults={
                    "employee_id": "ADM-EXEC-001",
                    "department_access": "GLOBAL",
                    "office_location": "Executive Administration Suite 100",
                    "is_master_admin": True,
                }
            )
            self.stdout.write(self.style.SUCCESS("  [+] Configured AdminProfile for admin."))

        self.stdout.write(self.style.SUCCESS("Phase 2 seed completed successfully."))
