"""
annotate/signals.py -- handlers for cross-app signals.

annotate is above archive in the dependency graph, so it is allowed
to import from archive.signals (not the other way around).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from django.db.models.signals import post_save

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.archive.signals import media_copied
from papadapi.common.bin import binned, restored
from papadapi.common.functions import tag_many

if TYPE_CHECKING:
    from datetime import datetime

    from django.db.models import QuerySet


def on_media_copied(
    sender: type,
    old_uuid: str,
    new_uuid: str,
    copy_tags: bool = False,
    **kwargs: object,
) -> None:
    """Duplicate all annotations from old_uuid to new_uuid.

    Each copy is a new row with its own uuid. Deleted notes stay behind: their
    author did not want them, and the copy may be in another collection.
    A reply answers the copy of its parent, so parents go first.
    """
    group = MediaStore.objects.get(uuid=new_uuid).group
    copies: dict[int, Annotation] = {}
    tags = []
    for annotation in (
        Annotation.objects.filter(media_reference_id=old_uuid, is_delete=False)
        .order_by("id")
        .prefetch_related("tags")
    ):
        old_id = annotation.pk
        tags.append((annotation, [tag.name for tag in annotation.tags.all()]))
        annotation.pk = None
        annotation._state.adding = True
        annotation.uuid = uuid.uuid4()
        annotation.origin = None
        annotation.reply_to = copies.get(annotation.reply_to_id or 0)
        annotation.media_reference_id = new_uuid
        # Without this the copy keeps the old collection, and with it the old
        # collection's audience.
        annotation.group = group
        annotation.save()
        copies[old_id] = annotation
    if copy_tags:
        tag_many(tags)


def on_media_saved(
    sender: type,
    instance: MediaStore,
    created: bool = False,
    update_fields: frozenset[str] | None = None,
    **kwargs: object,
) -> None:
    """Hide or show the notes together with their recording."""
    # This search reads every note. A new recording has none yet, and a conversion
    # saves its state many times.
    if created:
        return
    if update_fields is not None and "is_public" not in update_fields:
        return
    Annotation.objects.filter(
        media_reference_id__contains=str(instance.uuid)
    ).exclude(is_public=instance.is_public).update(is_public=instance.is_public)


def _notes_on(recording: MediaStore) -> QuerySet[Annotation]:
    return Annotation.objects.filter(media_reference_id__contains=str(recording.uuid))


def on_media_binned(
    sender: type, item: MediaStore, delete_at: datetime, **kwargs: object
) -> None:
    _notes_on(item).filter(is_delete=False).update(is_delete=True, delete_at=delete_at)


def on_media_restored(
    sender: type, item: MediaStore, delete_at: datetime, **kwargs: object
) -> None:
    """The notes that went with the recording carry the same time, to the
    microsecond. A note that was deleted before stays in the bin."""
    _notes_on(item).filter(delete_at=delete_at).update(is_delete=False, delete_at=None)


binned.connect(
    on_media_binned, sender=MediaStore, dispatch_uid="annotate.notes_go_to_bin"
)
restored.connect(
    on_media_restored, sender=MediaStore, dispatch_uid="annotate.notes_come_back"
)
media_copied.connect(
    on_media_copied,
    dispatch_uid="annotate.copy_annotations_on_media_copied",
)
post_save.connect(
    on_media_saved,
    sender=MediaStore,
    dispatch_uid="annotate.notes_follow_media_visibility",
)
