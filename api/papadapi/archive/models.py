from __future__ import annotations

import hashlib
import os
import uuid
from functools import partial
from typing import TYPE_CHECKING, Any, Self

from django.core.files.base import ContentFile
from django.db import models

if TYPE_CHECKING:
    from typing import IO
from django.urls import reverse
from django.utils.translation import gettext as _
from djrichtextfield.models import RichTextField

from papadapi.common.bin import Binnable, HoldsFiles
from papadapi.common.models import new_token
from papadapi.common.photos import square_photo


def hash_file(file: IO[bytes], block_size: int = 65536) -> str:
    hasher = hashlib.md5(usedforsecurity=False)
    for buf in iter(partial(file.read, block_size), b""):
        hasher.update(buf)
    return hasher.hexdigest()


def upload_to(instance: MediaStore, filename: str) -> str:
    """
    :type instance: dolphin.models.File
    """
    instance.upload.open()
    _, filename_ext = os.path.splitext(filename)

    return f"archive/{hash_file(instance.upload)}{filename_ext}"


def consent_path(instance: MediaStore, filename: str) -> str:
    return f"consent/{uuid.uuid4().hex}{os.path.splitext(filename)[1][:10]}"


def clean_path(instance: MediaStore, filename: str) -> str:
    return f"clean/{uuid.uuid4().hex}.m4a"


def cover_path(instance: MediaStore, filename: str) -> str:
    return f"cover/{uuid.uuid4().hex}.jpg"


class MediaStoreQuerySet(models.QuerySet["MediaStore"]):
    def shown(self) -> Self:
        """With all that MediaStoreSerializer reads, so that a list of many
        recordings does not go to the database for each of them."""
        # No join for the collection and the maker: it saves two trips, but the
        # wider rows made no list faster, and the similar recordings slower
        return self.prefetch_related(
            "tags", "created_by", "group__extra_group_questions"
        )


class MediaStore(Binnable):
    objects = MediaStoreQuerySet.as_manager()

    class ProcessingStatus(models.TextChoices):
        YET_TO_PROCESS = "Yet to process", _("Media processing yet to start")
        VIDEO_IDENTIFIED = "Video identified", _("Media identified as Video")
        AUDIO_IDENTIFIED = "Audio identified", _("Media identified as Audio")
        PROCESSING_STARTED = "Processing started", _(
            "Media processing started. This will take a long time."
        )
        PROCESSING_COMPLETED = "Processing completed", _(
            "Media processing completed. Stream will be available soon"
        )
        PROCESSING_ERROR = "Processing error", _(
            "Media processing error. Notify admin to take a look at this"
        )
        MEDIA_UNKNOWN = "Media unknown", _(
            "The uploaded media is not recognized as audio/video. "
            "Notify admin if you think this is a mistake"
        )
        STREAM_UPLOADING = "Stream uploading", _("Media streams have started uploading")
        STREAM_COMPLETED = "Stream completed", _("Media streams upload completed")
        STREAM_UPLOAD_ERROR = "Stream upload error", _(
            "Media streams upload error. Notify admin to take a look at this"
        )

    upload = models.FileField(
        _("Uploaded Archive"),
        max_length=100,
        upload_to=upload_to,
        blank=True,
        null=True,
    )
    uuid = models.UUIDField(default=uuid.uuid4, editable=False)
    name = models.CharField(_("Name"), max_length=300)
    description = RichTextField(_("Description"))
    tags = models.ManyToManyField("common.Tags", verbose_name=_("tags"))
    is_public = models.BooleanField(_("Public"), default=True)
    group = models.ForeignKey(
        "common.Group",
        verbose_name=_("Group belonging to"),
        on_delete=models.CASCADE,
        default=1,
    )
    extra_group_response = models.JSONField(blank=True, null=True, default=list)
    is_delete = models.BooleanField(_("User requested soft delete ?"), default=False)
    is_instance_admin_withheld = models.BooleanField(
        _("withheld by instance admin?"), default=False
    )
    is_instance_group_withheld = models.BooleanField(
        _("withheld by group admin?"), default=False
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        "users.User",
        verbose_name=_("Who created the media"),
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )
    orig_name = models.CharField(
        _("Original Media name"), max_length=500, default="None"
    )
    orig_size = models.PositiveBigIntegerField(_("File Size"), default=0)
    file_extension = models.CharField(_("File extension"), max_length=50, default="")
    media_processing_status = models.CharField(
        _("Media processing status"),
        max_length=100,
        default=ProcessingStatus.YET_TO_PROCESS,
        choices=ProcessingStatus.choices,
    )
    transcript_name = models.CharField(
        _("Transcript file name in storage"),
        max_length=500,
        blank=True,
        default="",
    )

    # Empty until the conversion is finished. A copy has the name of the original.
    stream_name = models.CharField(
        _("Main playlist of the converted streams"),
        max_length=200,
        blank=True,
        default="",
        editable=False,
    )

    # A visitor without an account sent it; see guests.py
    from_guest = models.BooleanField(default=False, editable=False)

    # Whose voice it is. A name and not an account: most speakers have none.
    speaker = models.CharField(
        _("Who speaks"), max_length=200, blank=True, default="", db_index=True
    )

    # What is spoken. A name and no code: many dialects have none.
    language = models.CharField(
        _("Language"), max_length=80, blank=True, default="", db_index=True
    )

    # When it was: "1974", "1974-05" or "1974-05-12". Often only the year is known.
    happened = models.CharField(
        _("When it was"), max_length=10, blank=True, default="", db_index=True
    )

    # The name of the place, and where it is on the map of the collection
    place = models.CharField(
        _("Where it was"), max_length=120, blank=True, default="", db_index=True
    )
    map_x = models.FloatField(blank=True, null=True, editable=False)
    map_y = models.FloatField(blank=True, null=True, editable=False)

    class Licence(models.TextChoices):
        UNSAID = "", _("Nobody said it")
        ASK = "ask", _("Ask the community first")
        SHARE = "by-nc-nd", _("Share it unchanged, with the name, not for money")
        USE = "by", _("Use and change it, with the name")
        FREE = "cc0", _("Free for everything")

    licence = models.CharField(
        max_length=10, choices=Licence.choices, blank=True, default=Licence.UNSAID
    )
    # Words before a hard story. Empty: there is no warning.
    warning = models.CharField(max_length=300, blank=True, default="")
    # Until this day is_public stays off, so that no other rule has to know it
    opens_on = models.DateField(null=True, blank=True)

    # The paper of the speaker opens this recording with it; see receipts.py
    receipt_key = models.CharField(
        max_length=40, blank=True, default="", db_index=True, editable=False
    )

    # How loud each part is, 0 to 100; see sound_shape in common/ffmpeg.py
    sound_shape = models.JSONField(default=list, blank=True, editable=False)

    # The speaker says yes in their own voice. Often with a name, so only those
    # who may change the recording can hear it.
    consent = models.FileField(
        _("The speaker says yes"),
        max_length=100,
        upload_to=consent_path,
        blank=True,
        default="",
    )
    consent_at = models.DateTimeField(blank=True, null=True)

    # A face or a place, to recognise the recording in a list
    cover = models.FileField(
        _("Cover photo"), max_length=100, upload_to=cover_path, blank=True, default=""
    )
    # The same photo for a list. Empty for a cover from before there was one.
    cover_small = models.FileField(
        max_length=100, upload_to=cover_path, blank=True, default="", editable=False
    )

    # With less wind and hum, for who wants it. The original stays as it is.
    clean_sound = models.FileField(
        _("Cleaned sound"),
        max_length=100,
        upload_to=clean_path,
        blank=True,
        default="",
    )

    # [{"start": 12.5, "name": "The flood", "picture": "🌧️"}]; see chapters.py
    chapters = models.JSONField(default=list, blank=True, editable=False)
    # The same shape: from here on this person speaks
    turns = models.JSONField(default=list, blank=True, editable=False)

    more_file_fields = ("transcript_name", "stream_name")

    class Meta:
        verbose_name = _("MediaStore")
        verbose_name_plural = _("MediaStores")
        # Not unique: nobody has looked for doubles in old archives
        indexes = [models.Index(fields=["uuid"], name="recording_uuid")]

    def __str__(self) -> str:
        return str(self.uuid)

    def save(self, *args: Any, **kwargs: Any) -> None:
        # Here, so that no way to change a cover leaves the old photo in the lists
        if not self.cover:
            self.cover_small = ""
        elif not self.cover._committed:  # type: ignore[attr-defined]  # TYPE_DEBT: the stubs do not know it
            small = square_photo(self.cover.file)
            self.cover_small = ContentFile(small, "small.jpg") if small else ""
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("MediaStore_detail", kwargs={"pk": self.pk})


class TakeBack(models.Model):
    """A speaker wants a recording back, or a listener reports a problem.
    A keeper must answer.

    The uuid is the only key that the speaker has, for they may have no account.
    The row stays when the recording is erased, so that the link still answers.
    """

    class Kind(models.TextChoices):
        TAKE_BACK = "take_back", _("It is my voice")
        PROBLEM = "problem", _("Something is wrong with it")

    class Decision(models.TextChoices):
        WAITING = "", _("Waiting")
        REMOVED = "removed", _("Removed")
        KEPT = "kept", _("Kept")

    uuid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey("common.Group", on_delete=models.CASCADE)
    recording = models.ForeignKey(MediaStore, on_delete=models.SET_NULL, null=True)
    recording_name = models.TextField()
    kind = models.CharField(
        max_length=10, choices=Kind.choices, default=Kind.TAKE_BACK
    )
    who = models.CharField(
        _("Who asks, and how to reach them"), max_length=200, blank=True, default=""
    )
    reason = models.TextField(blank=True, default="", max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    decision = models.CharField(
        max_length=10, choices=Decision.choices, default=Decision.WAITING, blank=True
    )
    answer = models.TextField(blank=True, default="", max_length=2000)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["decided_at", "created_at"]

    def __str__(self) -> str:
        return f"{self.recording_name}: {self.decision or 'waiting'}"


class Favourite(models.Model):
    """A recording that a person wants to find again. Nobody else sees it."""

    user = models.ForeignKey("users.User", on_delete=models.CASCADE)
    recording = models.ForeignKey(MediaStore, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "recording"], name="one_favourite")
        ]

    def __str__(self) -> str:
        return f"{self.user} {self.recording}"


def list_path(instance: PlayList, filename: str) -> str:
    return f"list/{uuid.uuid4().hex}{os.path.splitext(filename)[1][:10]}"


class PlayList(HoldsFiles):
    """Recordings in an order that one person chose, with a name."""

    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    owner = models.ForeignKey("users.User", on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    # Who has the link can open it, and hears only what they may hear anyway
    is_shared = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    # The voice that opens the radio programme; see play_lists.py
    greeting = models.FileField(
        max_length=100, upload_to=list_path, blank=True, default=""
    )
    programme = models.FileField(
        max_length=100, upload_to=list_path, blank=True, default=""
    )

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name


class PlayListItem(models.Model):
    play_list = models.ForeignKey(
        PlayList, on_delete=models.CASCADE, related_name="items"
    )
    recording = models.ForeignKey(MediaStore, on_delete=models.CASCADE)
    order = models.PositiveIntegerField()

    class Meta:
        ordering = ["order", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["play_list", "recording"], name="once_in_a_list"
            )
        ]

    def __str__(self) -> str:
        return f"{self.play_list} {self.order}"


class SavedSearch(models.Model):
    """A search with a name, ready for its owner on every device."""

    user = models.ForeignKey("users.User", on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    # The part of the address after "?": the search page can open it as it is
    query = models.TextField()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="one_search_a_name")
        ]

    def __str__(self) -> str:
        return self.name


class GuestLink(models.Model):
    """The link that lets visitors record without an account. See guests.py."""

    group = models.OneToOneField(
        "common.Group", on_delete=models.CASCADE, primary_key=True
    )
    token = models.CharField(max_length=40, unique=True, default=new_token)
    # How many people can still use it
    left = models.PositiveSmallIntegerField()
    expires_at = models.DateTimeField()

    def __str__(self) -> str:
        return f"Guests of {self.group}"


class SpokenLine(models.Model):
    """One line of what is said; made from the stored file, see words.py."""

    recording = models.ForeignKey(
        MediaStore, on_delete=models.CASCADE, related_name="spoken"
    )
    start = models.FloatField()
    end = models.FloatField()
    text = models.TextField()

    class Meta:
        ordering = ("start", "id")


class ChatDoor(models.Model):
    """A chat in Telegram or WhatsApp with a guest link. See chats.py."""

    # A fingerprint: enough to know the chat again, not enough to call anybody
    chat = models.CharField(max_length=64, unique=True)
    token = models.CharField(max_length=40)
    # What they can take back
    last = models.ForeignKey(
        MediaStore, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    used_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Chat of {self.used_at:%Y-%m-%d}"
