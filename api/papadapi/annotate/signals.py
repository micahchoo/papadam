"""
annotate/signals.py -- handlers for cross-app signals.

annotate is above archive in the dependency graph, so it is allowed
to import from archive.signals (not the other way around).
"""

from __future__ import annotations

import uuid

from django.db.models.signals import post_save

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.archive.signals import media_copied


def on_media_copied(
    sender: type, old_uuid: str, new_uuid: str, **kwargs: object
) -> None:
    """Duplicate all annotations from old_uuid to new_uuid.

    Each copy is a new row with its own uuid; is_delete is preserved as-is.
    A reply answers the copy of its parent, so parents go first.
    """
    group = MediaStore.objects.get(uuid=new_uuid).group
    copies: dict[int, Annotation] = {}
    for annotation in Annotation.objects.filter(
        media_reference_id=old_uuid
    ).order_by("id"):
        old_id = annotation.pk
        annotation.pk = None
        annotation._state.adding = True
        annotation.uuid = uuid.uuid4()
        annotation.reply_to = copies.get(annotation.reply_to_id or 0)
        annotation.media_reference_id = new_uuid
        # Without this the copy keeps the old collection, and with it the old
        # collection's audience.
        annotation.group = group
        annotation.save()
        copies[old_id] = annotation


def on_media_saved(sender: type, instance: MediaStore, **kwargs: object) -> None:
    """Hide or show the notes together with their recording."""
    Annotation.objects.filter(
        media_reference_id__contains=str(instance.uuid)
    ).exclude(is_public=instance.is_public).update(is_public=instance.is_public)


media_copied.connect(
    on_media_copied,
    dispatch_uid="annotate.copy_annotations_on_media_copied",
)
post_save.connect(
    on_media_saved,
    sender=MediaStore,
    dispatch_uid="annotate.notes_follow_media_visibility",
)
