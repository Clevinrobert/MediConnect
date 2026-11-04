"""
Seed Roles Management Command
Idempotently provisions the initial system roles: PATIENT, DOCTOR, ADMIN, RECEPTIONIST.
"""

from django.core.management.base import BaseCommand
from apps.accounts.models import Role
from shared.database.base import INITIAL_ROLES


class Command(BaseCommand):
    help = "Seed initial hospital system roles into the authoritative database."

    def handle(self, *args, **options):
        self.stdout.write("Seeding MediConnect system roles...")
        created_count = 0
        existing_count = 0

        for role_data in INITIAL_ROLES:
            role_name = role_data["name"]
            desc = role_data["description"]
            obj, created = Role.objects.get_or_create(
                role_name=role_name,
                defaults={"description": desc}
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"  [+] Created role: {role_name}"))
            else:
                existing_count += 1
                self.stdout.write(self.style.WARNING(f"  [=] Role already exists: {role_name}"))

        self.stdout.write(self.style.SUCCESS(
            f"Role provisioning complete. Created: {created_count}, Existing: {existing_count}."
        ))

