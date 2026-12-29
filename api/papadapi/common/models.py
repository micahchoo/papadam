from __future__ import annotations

import secrets
import uuid
from typing import Any

from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from djrichtextfield.models import RichTextField

from papadapi.common.bin import HoldsFiles, erase_at_once


def tag_name(typed: str) -> str:
    """The one way to write a tag: "Rain " and "rain" are the same tag."""
    return typed.strip().lower()


class Tags(models.Model):
    name = models.CharField(_("tag name"), max_length=100)
    count = models.PositiveIntegerField(_("Count of this tag"), default=1)

    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True, editable=False)

    class Meta:
        verbose_name = _("Tags")
        verbose_name_plural = _("Tags")
        constraints = [models.UniqueConstraint(fields=["name"], name="one_tag_name")]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        """For the admin pages; everything else goes through find_tags."""
        self.name = tag_name(self.name)

    def get_absolute_url(self) -> str:
        return reverse("Tags_detail", kwargs={"pk": self.pk})


class Question(models.Model):

    question_type_choices = (
        ("text", "Text"),
        ("number", "Number"),
    )

    question = models.TextField(_("Question"))
    question_type = models.CharField(
        _("Question Type"), max_length=50, choices=question_type_choices
    )
    question_mandatory = models.BooleanField(default=False)
    group_question = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True, editable=False)
    created_by = models.ForeignKey(
        "users.User",
        verbose_name=_("Who created the question"),
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )

    class Meta:
        verbose_name = _("Question")
        verbose_name_plural = _("Questions")

    def __str__(self) -> str:
        return self.question

    def get_absolute_url(self) -> str:
        return reverse("Question_detail", kwargs={"pk": self.pk})


def map_path(instance: models.Model, filename: str) -> str:
    return f"map/{uuid.uuid4().hex}.jpg"


class Group(HoldsFiles):
    name = models.CharField(_("Group Name"), max_length=200)
    description = RichTextField(_("Group description"), blank=True, null=True)
    is_active = models.BooleanField(_("Is group Actve"), default=True)
    is_public = models.BooleanField(_("Public group "), default=True)
    users = models.ManyToManyField(
        "users.User", through="common.Membership", verbose_name=_("Users")
    )
    group_extra_questions = models.JSONField(default=dict, blank=True, null=True)
    extra_group_questions = models.ManyToManyField(
        "common.Question", verbose_name=_("Questions")
    )
    # {"colour": 0-7, "shape": "...", "picture": "🥁"}; see marks.py.
    # Empty: the pages choose a colour and a shape from the id.
    mark = models.JSONField(default=dict, blank=True)
    # The same in every archive that has a copy; see importexport/sync.py
    origin = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    # Drawn or chosen by the community; see archive/places.py
    map_picture = models.FileField(
        max_length=100, upload_to=map_path, blank=True, default=""
    )
    delete_wait_for = models.IntegerField(_("Wait before delete"), default=0)
    # Set when a keeper asks to erase the collection; see common/tasks.py
    delete_at = models.DateTimeField(_("Erase after"), blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True, editable=False)

    def __str__(self) -> str:
        return self.name


class Membership(models.Model):
    """A person in a collection, and what they may do there.

    The rules are in common/permissions.py. ``group.users.add(user)`` makes a
    contributor; pass ``through_defaults={"role": ...}`` for another role.
    """

    class Role(models.TextChoices):
        LISTENER = "listener", _("Listener")
        CONTRIBUTOR = "contributor", _("Contributor")
        KEEPER = "keeper", _("Keeper")

    # The table and its key type are those of the plain many-to-many before it
    id = models.AutoField(primary_key=True)
    group = models.ForeignKey(
        Group, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(
        max_length=12, choices=Role.choices, default=Role.CONTRIBUTOR
    )

    class Meta:
        db_table = "common_group_users"
        unique_together = (("group", "user"),)

    def __str__(self) -> str:
        return f"{self.user} in {self.group}: {self.role}"


class PartialUpload(models.Model):
    """A file that is still arriving. See common/uploads.py."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user = models.ForeignKey("users.User", on_delete=models.CASCADE)
    name = models.CharField(max_length=300)
    content_type = models.CharField(max_length=100, blank=True)
    size = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    # The uuid of the recording that it became
    finished_as = models.UUIDField(blank=True, null=True)

    def __str__(self) -> str:
        return self.name


def new_token() -> str:
    return secrets.token_urlsafe(16)


class Invite(models.Model):
    """The link that lets a person join a collection. See common/invites.py."""

    group = models.OneToOneField(
        Group, on_delete=models.CASCADE, related_name="invite", primary_key=True
    )
    token = models.CharField(max_length=40, unique=True, default=new_token)
    # Never a keeper: a link travels further than the person who sent it wants
    role = models.CharField(
        max_length=12,
        choices=[
            c for c in Membership.Role.choices if c[0] != Membership.Role.KEEPER.value
        ],
    )
    expires_at = models.DateTimeField(_("Works until"))

    def __str__(self) -> str:
        return f"Invitation to {self.group}"


class JoinRequest(models.Model):
    """A person asks to come into a private collection. See common/asks.py."""

    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    user = models.ForeignKey("users.User", on_delete=models.CASCADE)
    words = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    refused = models.BooleanField(default=False)

    class Meta:
        unique_together = (("group", "user"),)

    def __str__(self) -> str:
        return f"{self.user} asks for {self.group}"


class Activity(models.Model):
    """One thing that somebody did in a collection. See common/activity.py."""

    class Did(models.TextChoices):
        ADDED = "added", _("Added")
        CHANGED = "changed", _("Changed")
        REMOVED = "removed", _("Removed")
        RESTORED = "restored", _("Took back")

    class Kind(models.TextChoices):
        RECORDING = "recording", _("Recording")
        NOTE = "note", _("Note")
        PERSON = "person", _("Person")
        COLLECTION = "collection", _("Collection")
        THING = "thing", _("Thing")
        TO_DO = "to_do", _("To do")

    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    # Empty for a guest, and for a person who deleted their account
    who = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, blank=True, null=True
    )
    did = models.CharField(max_length=8, choices=Did.choices)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    # Of the recording, also for a note. It stays when the recording is erased.
    name = models.CharField(max_length=200)
    recording = models.UUIDField(blank=True, null=True)
    at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"{self.did} {self.kind}: {self.name}"


# ── UIConfig defaults ─────────────────────────────────────────────────────────


def _default_player_controls() -> dict[str, Any]:
    return {
        "skip_seconds": [10, 30],
        "show_waveform": True,
        "show_transcript": False,
        "default_quality": "auto",
    }


def _default_annotations_config() -> dict[str, Any]:
    return {
        "allow_images": True,
        "allow_audio": True,
        "allow_video": True,
        "allow_media_ref": True,
        "time_range_input": "slider",
    }


def _default_exhibit_config() -> dict[str, bool]:
    return {"enabled": True}


# ── UIConfig model ────────────────────────────────────────────────────────────


class TagPicture(models.Model):
    """A picture for a tag in one collection, for people who do not read."""

    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    tag = models.ForeignKey(Tags, on_delete=models.CASCADE)
    # An emoji: nothing to upload, and it shows without a network
    picture = models.CharField(max_length=16)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "tag"], name="one_tag_picture")
        ]

    def __str__(self) -> str:
        return f"{self.picture} {self.tag}"


class UIConfig(models.Model):
    class Profile(models.TextChoices):
        STANDARD = "standard", "Standard"
        ICON = "icon", "Icon"
        VOICE = "voice", "Voice"
        HIGH_CONTRAST = "high-contrast", "High Contrast"

    class ColorScheme(models.TextChoices):
        DEFAULT = "default", "Default"
        WARM = "warm", "Warm"
        COOL = "cool", "Cool"
        HIGH_CONTRAST = "high-contrast", "High Contrast"

    group = models.OneToOneField(
        "common.Group",
        on_delete=models.CASCADE,
        related_name="uiconfig",
    )
    profile = models.CharField(
        choices=Profile.choices, default=Profile.STANDARD, max_length=20
    )
    # branding
    brand_name = models.CharField(max_length=100, default="Papad.alt")
    brand_logo_url = models.CharField(max_length=500, blank=True, default="")
    primary_color = models.CharField(max_length=7, default="#1e3a5f")
    accent_color = models.CharField(max_length=7, default="#3b82f6")
    # localisation
    language = models.CharField(max_length=10, default="en")
    # appearance
    icon_set = models.CharField(max_length=200, default="default")
    font_scale = models.FloatField(default=1.0)
    color_scheme = models.CharField(
        choices=ColorScheme.choices, default=ColorScheme.DEFAULT, max_length=20
    )
    # accessibility
    voice_enabled = models.BooleanField(default=False)
    offline_first = models.BooleanField(default=False)
    # complex sub-configs
    player_controls = models.JSONField(default=_default_player_controls)
    annotations_config = models.JSONField(default=_default_annotations_config)
    exhibit_config = models.JSONField(default=_default_exhibit_config)
    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True, editable=False)

    class Meta:
        verbose_name = "UI Configuration"

    def __str__(self) -> str:
        return f"UIConfig({self.group})"


# ── Signal: auto-create UIConfig when Group is created ───────────────────────

from django.db.models.signals import post_delete, post_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402


@receiver(post_save, sender=Group)
def create_group_uiconfig(
    sender: type[Group], instance: Group, created: bool, **kwargs: Any,
) -> None:
    if created:
        UIConfig.objects.get_or_create(group=instance)


class FileProof(models.Model):
    """The fingerprint of a stored file. See common/proof.py."""

    class State(models.TextChoices):
        GOOD = "good", _("The same as on the first day")
        CHANGED = "changed", _("Changed")
        MISSING = "missing", _("Gone")

    name = models.CharField(max_length=500, unique=True)
    size = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)
    since = models.DateTimeField()
    checked_at = models.DateTimeField()
    state = models.CharField(max_length=7, choices=State.choices, default=State.GOOD)

    def __str__(self) -> str:
        return f"{self.name}: {self.state}"


@receiver(post_delete, sender=Group, dispatch_uid="common.map_goes_with_collection")
def _erase_map(sender: type, instance: Group, **_: object) -> None:
    erase_at_once(instance.map_picture.name)


class OwnWords(models.Model):
    """One sentence of the screens as a speaker of the language says it."""

    language = models.CharField(max_length=40)
    # Its name in ui/messages/en.json, and the English words of that day
    key = models.CharField(max_length=100)
    english = models.TextField()
    text = models.TextField()
    changed_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["language", "key"]
        constraints = [
            models.UniqueConstraint(fields=["language", "key"], name="one_sentence")
        ]

    def __str__(self) -> str:
        return f"{self.language}: {self.key}"


class NumbersLink(models.Model):
    """The link with the numbers of this archive, one at most. See numbers.py."""

    token = models.CharField(max_length=40, unique=True, default=new_token)
    made_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Numbers since {self.made_at:%Y-%m-%d}"


class HelpedArchive(models.Model):
    """An archive somewhere else that a person helps: the link with its numbers."""

    person = models.ForeignKey(
        "users.User", on_delete=models.CASCADE, related_name="helped_archives"
    )
    link = models.URLField(max_length=500)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["person", "link"], name="helped_once")
        ]

    def __str__(self) -> str:
        return self.link
