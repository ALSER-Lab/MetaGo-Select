import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Idempotently create or update the configured shared demo user."

    def handle(self, *args, **options):
        email = os.getenv("DEMO_USER_EMAIL", "").strip().casefold()
        password = os.getenv("DEMO_USER_PASSWORD", "")
        if not email or not password:
            raise CommandError("DEMO_USER_EMAIL and DEMO_USER_PASSWORD are required")

        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(email=email)
        user.set_password(password)
        user.save()
        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action} demo user {email}"))
