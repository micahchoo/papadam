import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from papadapi.common.bin import HoldsFiles


def hello_path(instance: "User", filename: str) -> str:
    return f"hello/{uuid.uuid4().hex}.m4a"


class User(AbstractUser, HoldsFiles):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # What came later is new to this person; see annotate/news.py
    news_seen_at = models.DateTimeField(default=timezone.now, editable=False)

    # Who they are, in their own voice; see hello.py
    hello = models.FileField(upload_to=hello_path, blank=True, default="")

    def __str__(self) -> str:
        return self.username

    # djoser drops every field at registration that is not in this list
    REQUIRED_FIELDS = ["email", "first_name", "last_name"]
    USERNAME_FIELD = "username"


class LoginCard(models.Model):
    """A printed card that opens an account. See login_card.py."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True)
    fingerprint = models.CharField(max_length=64, unique=True)
    # Another password ends the card
    password_was = models.CharField(max_length=64)
    created_at = models.DateTimeField()
    used_at = models.DateTimeField(blank=True, null=True)

    def __str__(self) -> str:
        return f"Card of {self.user}"


class SecondStep(models.Model):
    """The code of a phone, asked for after the password. See second_step.py."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True)
    secret = models.CharField(max_length=64)
    # Empty until the phone has shown its first right code
    on_since = models.DateTimeField(blank=True, null=True)
    # Fingerprints of the codes on paper
    spare = models.JSONField(default=list, blank=True)
    # A code that was used is not good a second time
    last_turn = models.BigIntegerField(default=0)
    wrong = models.PositiveSmallIntegerField(default=0)
    wrong_at = models.DateTimeField(blank=True, null=True)

    def __str__(self) -> str:
        return f"Second step of {self.user}"
