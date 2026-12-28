"""What must happen when something of an archive is erased for ever.

It is remembered, so that another archive cannot bring it back. The file of an
export or an import goes with its request.
"""

from __future__ import annotations

from django.db.models.signals import post_delete
from django.dispatch import receiver

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase_at_once
from papadapi.common.models import Group
from papadapi.importexport.models import Erased, IERequest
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


@receiver(post_delete, sender=IERequest, dispatch_uid="importexport.request_erased")
def _erase_file(sender: type, instance: IERequest, **_: object) -> None:
    """Also when the account goes: without the request nobody can find the file."""
    erase_at_once(instance.requested_file.name)
