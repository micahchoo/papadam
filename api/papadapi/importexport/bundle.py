"""The file format of an export: a tar with ``data.json`` and the media files.

``data.json`` holds ``archive``: the recordings by uuid, each with its notes. The
uuid is the one from the archive where the item was made, so that a second import
knows what is here already.
An export of one note has the single key ``annotation`` there instead. An
export of a collection also has ``group``, ``things`` and ``to_do``.
"""

from __future__ import annotations

import json
import os
import tarfile
import uuid
from tempfile import TemporaryDirectory
from typing import IO, TYPE_CHECKING, Any

import structlog
from django.contrib.auth.models import AnonymousUser
from django.core.files import File
from django.db.models import Q

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.archive.words import lines_of
from papadapi.common.permissions import user_can_change, visible_items
from papadapi.common.stored_files import fetched

if TYPE_CHECKING:
    from collections.abc import Iterable

    from django.db.models import QuerySet
    from django.db.models.fields.files import FieldFile

    from papadapi.common.models import Group
    from papadapi.users.models import User

log = structlog.get_logger(__name__)

NOTE_FILES = ("annotation_image", "annotation_audio", "annotation_video")


class BadBundleError(Exception):
    """The file is not an export, or a part of it is missing."""


# ── Reading ───────────────────────────────────────────────────────────────────


class BundleReader:
    """Read an export that somebody sent. Trust nothing in it.

    Files come straight out of the tar and are never unpacked to disk, so a
    name in it such as ``/etc/passwd`` cannot reach a file of the server.
    """

    def __init__(self, source: IO[bytes]) -> None:
        try:
            # Uncompressed only: a small compressed file can unpack without end
            self._tar = tarfile.open(fileobj=source, mode="r:")  # noqa: SIM115 - open as long as self
            self.data = json.load(self.open("data.json"))
        except (tarfile.TarError, ValueError) as exc:
            raise BadBundleError(str(exc)) from exc
        if not isinstance(self.data, dict):
            raise BadBundleError("data.json is not an object")

    def open(self, name: str) -> File:
        try:
            member = self._tar.getmember(name)
        except KeyError as exc:
            raise BadBundleError(f"missing: {name}") from exc
        # A link could point at another member; only plain files have content
        content = self._tar.extractfile(member) if member.isreg() else None
        if content is None:
            raise BadBundleError(f"not a file: {name}")
        file = File(content, os.path.basename(name))
        file.size = member.size  # else Django looks for the name on the disk
        return file


# ── Writing ───────────────────────────────────────────────────────────────────


class BundleWriter:
    def __init__(self, target: IO[bytes]) -> None:
        self._tar = tarfile.open(fileobj=target, mode="w")  # noqa: SIM115 - see close()
        self._names: set[str] = set()

    def close(self, data: dict[str, Any]) -> None:
        with TemporaryDirectory() as folder:
            path = os.path.join(folder, "data.json")
            with open(path, "w") as f:
                json.dump(data, f)
            self._tar.add(path, "data.json")
        self._tar.close()

    def add_file(self, field: FieldFile) -> str:
        """Put a stored file in the bundle and return its name there."""
        with fetched(field.name or "") as path:
            name = os.path.basename(path)
            if name in self._names:
                name = f"{uuid.uuid4().hex}-{name}"
            self._names.add(name)
            self._tar.add(path, name)
        return name


def describe_group(group: Group, bundle: BundleWriter) -> dict[str, Any]:
    picture = group.map_picture
    return {
        **({"map_file_name": bundle.add_file(picture)} if picture else {}),
        "origin": str(group.origin),
        "group_name": group.name,
        "group_visibility": group.is_public,
        "group_mark": group.mark,
        "group_description": group.description,
        "questions": [
            {
                "question": q.question,
                "question_type": q.question_type,
                "question_mandatory": q.question_mandatory,
            }
            for q in group.extra_group_questions.all()
        ],
    }


def notes_of(media: MediaStore) -> QuerySet[Annotation]:
    found = Annotation.objects.filter(
        media_reference_id=str(media.uuid), is_delete=False
    )
    # What describe_note reads, so that it does not ask for each note
    return found.select_related("reply_to").prefetch_related("tags").order_by("id")


def describe_notes(
    notes: Iterable[Annotation], bundle: BundleWriter
) -> dict[str, dict[str, Any]]:
    return {str(n.world_id): describe_note(n, bundle) for n in notes}


def describe_recording(
    media: MediaStore, bundle: BundleWriter, person: User
) -> dict[str, Any]:
    consent: dict[str, Any] = {}
    if media.consent and user_can_change(person, media.group, media.created_by_id):
        consent = {
            "consent_file_name": bundle.add_file(media.consent),
            "consent_at": media.consent_at.isoformat() if media.consent_at else None,
        }
    cover = {"cover_file_name": bundle.add_file(media.cover)} if media.cover else {}
    return {
        **consent,
        **cover,
        "name": media.name,
        "description": media.description,
        "speaker": media.speaker,
        "language": media.language,
        "happened": media.happened,
        "place": media.place,
        "map_x": media.map_x,
        "map_y": media.map_y,
        "licence": media.licence,
        "warning": media.warning,
        "chapters": media.chapters,
        "turns": media.turns,
        "words": lines_of(media),
        "opens_on": media.opens_on.isoformat() if media.opens_on else None,
        "tags": ",".join(t.name for t in media.tags.all()),
        "is_public": media.is_public,
        "answers": media.extra_group_response or [],
        "media_file_name": bundle.add_file(media.upload),
        "media_type": media.file_extension,
        "annotations": describe_notes(notes_of(media), bundle),
    }


def _points_at(note: Annotation) -> str | None:
    """Only a recording that the reader of the bundle may know of: one of the
    same collection, or one that is open to all."""
    if not note.media_ref_uuid:
        return None
    known = Q(group=note.group_id) | visible_items(AnonymousUser())
    media = MediaStore.objects.filter(
        known, uuid=note.media_ref_uuid, is_delete=False
    ).first()
    return str(media.world_id) if media else None


def describe_note(note: Annotation, bundle: BundleWriter) -> dict[str, Any]:
    data: dict[str, Any] = {
        "annotation_text": note.annotation_text,
        "annotation_type": note.annotation_type,
        "is_question": note.is_question,
        "names_person": note.names_person,
        "said_again": note.said_again,
        "said_in": note.said_in,
        "media_target": note.media_target,
        "tags": ",".join(t.name for t in note.tags.all()),
        "reply_to": str(note.reply_to.world_id) if note.reply_to else None,
        "media_ref_uuid": _points_at(note),
    }
    for field in NOTE_FILES:
        stored: FieldFile = getattr(note, field)
        if stored:
            data[field] = bundle.add_file(stored)
    return data
