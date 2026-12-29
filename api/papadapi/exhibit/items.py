"""The recordings and notes that the steps of an exhibit show, for one person."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db.models import Q

from papadapi.annotate.models import Annotation
from papadapi.annotate.permissions import to_uuid
from papadapi.annotate.serializers import AnnotationSerializer
from papadapi.archive.models import MediaStore
from papadapi.archive.serializers import MediaStoreSerializer
from papadapi.common.permissions import visible_items

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser

    from papadapi.users.models import User


def add_items(blocks: list[dict[str, Any]], user: User | AnonymousUser) -> None:
    """Give each block its ``recording`` and its ``note``, as their own addresses
    would answer. None: there is none, it is gone, or it is not for *user*."""
    readable = Q(visible_items(user), is_delete=False)
    recordings = MediaStore.objects.filter(readable)
    # An old note can hold the full address of its recording
    on = {
        note: to_uuid(note.media_reference_id)
        for note in Annotation.objects.filter(
            readable, uuid__in={b["annotation_uuid"] for b in blocks} - {None}
        ).shown()
    }
    there = set(
        recordings.filter(uuid__in={uuid for uuid in on.values() if uuid}).values_list(
            "uuid", flat=True
        )
    )
    shown = recordings.filter(uuid__in={b["media_uuid"] for b in blocks} - {None})
    recording_of, note_of = (
        {item["uuid"]: item for item in items}
        for items in (
            MediaStoreSerializer(shown.shown(), many=True).data,
            AnnotationSerializer(
                [note for note, uuid in on.items() if uuid in there], many=True
            ).data,
        )
    )
    for block in blocks:
        block["recording"] = recording_of.get(block["media_uuid"])
        block["note"] = note_of.get(block["annotation_uuid"])
