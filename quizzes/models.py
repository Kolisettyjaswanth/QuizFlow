import uuid
from django.db import models


class Quiz(models.Model):
    owner = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    questions = models.JSONField()
    code = models.UUIDField(default=uuid.uuid4, unique=True)
    published = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=0)


class Attempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    name = models.CharField(max_length=80)
    score = models.PositiveIntegerField()
    # Ordered by locked question position. NULL means only the score was recorded.
    answers = models.JSONField(null=True, blank=True)
    submitted = models.DateTimeField(auto_now_add=True)
    receipt = models.UUIDField(unique=True)
