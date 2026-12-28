"""What a collection holds beside its recordings: things, and what is to be done."""

from __future__ import annotations

import os
import uuid

from django.db import models
from django.db.models.signals import post_delete
from django.utils.translation import gettext_lazy as _

from papadapi.archive.models import MediaStore
from papadapi.common.bin import Binnable, HoldsFiles, erase_at_once


def file_path(instance: models.Model, filename: str) -> str:
    return f"things/{uuid.uuid4().hex}{os.path.splitext(filename)[1][:10]}"


def _file() -> models.FileField:
    return models.FileField(
        max_length=100, upload_to=file_path, blank=True, default=""
    )


class OfCollection(Binnable):
    """Part of one collection, made by one person, and with the bin behind it."""

    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    group = models.ForeignKey("common.Group", on_delete=models.CASCADE)
    created_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_public = models.BooleanField(default=True)
    is_delete = models.BooleanField(default=False)

    class Meta:
        abstract = True


class Thing(OfCollection):
    """One page with a name, a picture and recordings."""

    class Kind(models.TextChoices):
        WORD = "word", _("A word of the dictionary")
        OBJECT = "object", _("An object or a photograph")
        RECIPE = "recipe", _("A recipe")

    kind = models.CharField(max_length=10, choices=Kind.choices, db_index=True)
    name = models.CharField(max_length=200)
    # The meaning of a word, the story of an object, or what a recipe needs
    text = models.TextField(blank=True, default="", max_length=5000)
    picture = _file()
    voice = _file()
    recordings: models.ManyToManyField[MediaStore, ThingRecording] = (
        models.ManyToManyField(MediaStore, through="ThingRecording", related_name="+")
    )

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name


class ThingRecording(models.Model):
    thing = models.ForeignKey(Thing, on_delete=models.CASCADE, related_name="links")
    recording = models.ForeignKey(MediaStore, on_delete=models.CASCADE)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["thing", "recording"], name="one_link")
        ]

    def __str__(self) -> str:
        return f"{self.thing} {self.recording}"


class ThingStep(HoldsFiles):
    """One step of a recipe: to read, to see, or to hear."""

    thing = models.ForeignKey(Thing, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveIntegerField()
    text = models.TextField(blank=True, default="", max_length=2000)
    picture = _file()
    voice = _file()

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self) -> str:
        return f"{self.thing} {self.order}"


class ToDo(OfCollection):
    """A promise of a meeting, or a problem. It is open until somebody shows proof."""

    class Kind(models.TextChoices):
        PROMISE = "promise", _("Somebody promised it")
        PROBLEM = "problem", _("Something is broken or missing")

    kind = models.CharField(max_length=10, choices=Kind.choices)
    text = models.CharField(max_length=500, blank=True, default="")
    # A name and not an account: most people in a meeting have none
    who = models.CharField(max_length=200, blank=True, default="")
    due = models.DateField(null=True, blank=True)
    place = models.CharField(max_length=120, blank=True, default="")
    picture = _file()
    voice = _file()
    # Where it was said
    recording = models.ForeignKey(
        MediaStore, on_delete=models.SET_NULL, null=True, blank=True
    )
    at = models.FloatField(null=True, blank=True)

    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(
        "users.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    done_text = models.CharField(max_length=500, blank=True, default="")
    done_picture = _file()

    class Meta:
        ordering = [models.F("due").asc(nulls_last=True), "pk"]

    def __str__(self) -> str:
        return self.text or self.kind


def _erased(sender: type, instance: HoldsFiles, **kwargs: object) -> None:
    """The bin erases files itself. This is for a step, and for a whole collection."""
    for name in instance.stored():
        erase_at_once(name)


for _model in (Thing, ThingStep, ToDo):
    post_delete.connect(
        _erased, sender=_model, dispatch_uid=f"things.erased.{_model.__name__}"
    )
