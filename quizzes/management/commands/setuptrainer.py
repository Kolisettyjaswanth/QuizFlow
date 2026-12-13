import os
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create a dedicated trainer account on first deployment."

    def handle(self, **kwargs):
        name = os.getenv("TRAINER_USERNAME", "trainer")
        if User.objects.filter(username=name).exists():
            return
        password = os.getenv("TRAINER_PASSWORD", "")
        if len(password) < 16:
            raise CommandError("Set TRAINER_PASSWORD to at least 16 characters.")
        User.objects.create_user(username=name, password=password)
