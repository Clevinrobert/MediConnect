"""
Seed Phase 2 Data Command
Idempotently provisions core hospital departments, specialities, and attaches
initial profiles to demo accounts (dr_smith, patient_john, receptionist_mary).
"""

from django.core.management.base import BaseCommand
from apps.accounts.models import User
from apps.core.models import (
    Department,
    Speciality,
    PatientProfile,
    DoctorProfile,
    DoctorSpeciality,
    ReceptionistProfile,
)


class Command(BaseCommand):
    help = "Seed initial hospital departments, specialities, and demo account profiles."

    def handle(self, *args, **options):
        self.stdout.write("Provisioning MediConnect clinical departments...")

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

        # Link demo doctor `dr_smith` to Cardiology
        dr_user = User.objects.filter(username="dr_smith").first()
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

        # Link demo patient `patient_john`
        patient_user = User.objects.filter(username="patient_john").first()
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

        # Link demo receptionist `receptionist_mary`
        rec_user = User.objects.filter(username="receptionist_mary").first()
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

        self.stdout.write(self.style.SUCCESS("Phase 2 seed completed successfully."))
