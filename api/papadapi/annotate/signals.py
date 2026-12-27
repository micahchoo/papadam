"""
annotate/signals.py -- handlers for cross-app signals.

annotate is above archive in the dependency graph, so it is allowed
to import from archive.signals (not the other way around).
"""

from __future__ import annotations

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.archive.signals import media_copied


def on_media_copied(
    sender: type, old_uuid: str, new_uuid: str, **kwargs: object
) -> None:
    """Duplicate all annotations from old_uuid to new_uuid.

    Preserves the original copy behaviour: PK is cleared so Django
    INSERT-s a new row; is_delete status is preserved as-is.
    """
    group = MediaStore.objects.get(uuid=new_uuid).group
    for annotation in Annotation.objects.filter(media_reference_id=old_uuid):
        annotation.pk = None
        annotation.media_reference_id = new_uuid
        # Without this the copy keeps the old collection, and with it the old
        # collection's audience.
        annotation.group = group
        annotation.save()


media_copied.connect(
    on_media_copied,
    dispatch_uid="annotate.copy_annotations_on_media_copied",
)
