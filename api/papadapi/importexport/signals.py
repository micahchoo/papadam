"""Remember what was erased for ever, so that another archive cannot bring it back."""

from __future__ import annotations

from django.db.models.signals import post_delete
from django.dispatch import receiver

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Group
from papadapi.importexport.models import Erased
from papadapi.things.models import Thing, ToDo


@receiver(post_delete, sender=MediaStore, dispatch_uid="sync.recording_erased")
@receiver(post_delete, sender=Annotation, dispatch_uid="sync.note_erased")
@receiver(post_delete, sender=Thing, dispatch_uid="sync.thing_erased")
@receiver(post_delete, sender=ToDo, dispatch_uid="sync.to_do_erased")
def _remember(
    sender: type, instance: MediaStore | Annotation | Thing | ToDo, **_: object
) -> None:
    group = Group.objects.filter(pk=instance.group_id or 0).first()
    if group:
        Erased.objects.get_or_create(collection=group.origin, item=instance.world_id)


@receiver(post_delete, sender=Group, dispatch_uid="sync.collection_erased")
def _forget(sender: type, instance: Group, **_: object) -> None:
    """The whole collection is gone; a file of it may bring all of it back."""
    if not Group.objects.filter(origin=instance.origin).exists():
        Erased.objects.filter(collection=instance.origin).delete()
