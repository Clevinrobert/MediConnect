"""
Seed Phase 3 Data Command
Provisions weekly working schedules, breaks, and sample appointments for demo doctor (dr_smith).
"""

from datetime import date, time, timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.core.models import DoctorProfile, PatientProfile, DoctorSchedule, DoctorBreak, Appointment


class Command(BaseCommand):
    help = "Seed weekly schedules, breaks, and sample appointments for Phase 3."

    def handle(self, *args, **options):
        self.stdout.write("Provisioning doctor availability schedules for dr_smith...")

        dr_profile = DoctorProfile.objects.filter(user__username="dr_smith").first()
        if not dr_profile:
            self.stdout.write(self.style.ERROR("dr_smith DoctorProfile not found. Run seed_phase2_data first."))
            return

        # 1. Weekly working schedule: Monday (0) to Friday (4) from 09:00 to 17:00 with 30-min slots
        schedules_created = 0
        for weekday in range(0, 5):  # Mon-Fri
            sched, created = DoctorSchedule.objects.get_or_create(
                doctor=dr_profile,
                weekday=weekday,
                start_time=time(9, 0),
                end_time=time(17, 0),
                defaults={
                    "slot_duration_minutes": 30,
                    "is_active": True
                }
            )
            if created:
                schedules_created += 1

        self.stdout.write(self.style.SUCCESS(f"  [+] Configured {schedules_created} working schedule shifts (Mon-Fri 09:00-17:00)."))

        # 2. Daily lunch break: 13:00 to 14:00
        lunch_break, created = DoctorBreak.objects.get_or_create(
            doctor=dr_profile,
            start_time=time(13, 0),
            end_time=time(14, 0),
            defaults={
                "description": "Lunch Break",
                "weekday": None,  # Applies to all active days
                "is_active": True
            }
        )
        if created:
            self.stdout.write(self.style.SUCCESS("  [+] Configured Daily Lunch Break (13:00 - 14:00)."))

        # 3. Sample upcoming appointment for patient_john
        patient_profile = PatientProfile.objects.filter(user__username="patient_john").first()
        if patient_profile:
            tomorrow = timezone.localdate() + timedelta(days=1)
            # Ensure tomorrow falls on Mon-Fri
            while tomorrow.weekday() >= 5:
                tomorrow += timedelta(days=1)

            sample_apt, apt_created = Appointment.objects.get_or_create(
                doctor=dr_profile,
                patient=patient_profile,
                appointment_date=tomorrow,
                start_time=time(10, 0),
                end_time=time(10, 30),
                defaults={
                    "appointment_type": "IN_PERSON",
                    "status": "CONFIRMED",
                    "reason_for_visit": "Routine preventive cardiovascular check-up and blood pressure monitoring."
                }
            )
            if apt_created:
                self.stdout.write(self.style.SUCCESS(f"  [+] Created sample confirmed appointment for patient_john on {tomorrow} at 10:00."))

        self.stdout.write(self.style.SUCCESS("Phase 3 seed completed successfully."))
