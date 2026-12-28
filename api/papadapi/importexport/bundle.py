"""The file format of an export: a tar with ``data.json`` and the media files.

``data.json`` holds ``archive``: the recordings by uuid, each with its notes.
An export of one note has the single key ``annotation`` there instead. An
export of a collection also has ``group``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tarfile
import uuid
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from typing import IO, TYPE_CHECKING, Any

import structlog
from django.core.files import File
from django.core.files.storage import default_storage

from papadapi.annotate.models import Annotation
from papadapi.common.permissions import user_can_change

if TYPE_CHECKING:
    from collections.abc import Iterator

    from django.db.models.fields.files import FieldFile

    from papadapi.archive.models import MediaStore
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
            self._tar = tarfile.open(fileobj=source, mode="r:")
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
        self._tar = tarfile.open(fileobj=target, mode="w")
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


@contextmanager
def fetched(stored: str) -> Iterator[str]:
    """A stored file on the disk, for as long as the block runs."""
    with TemporaryDirectory() as folder:
        if stored.endswith(".m3u8"):
            yield _join_stream(stored, folder)
        else:
            path = os.path.join(folder, os.path.basename(stored))
            _fetch(stored, path)
            yield path


def _fetch(stored: str, path: str) -> None:
    with default_storage.open(stored) as source, open(path, "wb") as target:
        shutil.copyfileobj(source, target)


def _join_stream(playlist: str, folder: str) -> str:
    """Join the pieces of a converted note into one file that plays anywhere."""
    stored = os.path.dirname(playlist)
    for name in default_storage.listdir(stored)[1]:
        _fetch(f"{stored}/{name}", os.path.join(folder, name))
    ending = ".mp4" if stored.startswith("annotate/video/") else ".m4a"
    path = os.path.join(folder, uuid.uuid4().hex + ending)
    subprocess.run(  # noqa: S603 — fixed program, and names that this app made
        ["ffmpeg", "-v", "error", "-i", os.path.basename(playlist), "-c", "copy", path],  # noqa: S607
        cwd=folder,
        check=True,
    )
    return path


def describe_group(group: Group) -> dict[str, Any]:
    return {
        "group_name": group.name,
        "group_visibility": group.is_public,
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


def describe_recording(
    media: MediaStore, bundle: BundleWriter, person: User
) -> dict[str, Any]:
    notes = Annotation.objects.filter(
        media_reference_id=str(media.uuid), is_delete=False
    ).order_by("id")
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
        "licence": media.licence,
        "warning": media.warning,
        "opens_on": media.opens_on.isoformat() if media.opens_on else None,
        "tags": ",".join(t.name for t in media.tags.all()),
        "is_public": media.is_public,
        "answers": media.extra_group_response or [],
        "media_file_name": bundle.add_file(media.upload),
        "media_type": media.file_extension,
        "annotations": {str(n.uuid): describe_note(n, bundle) for n in notes},
    }


def describe_note(note: Annotation, bundle: BundleWriter) -> dict[str, Any]:
    data: dict[str, Any] = {
        "annotation_text": note.annotation_text,
        "annotation_type": note.annotation_type,
        "media_target": note.media_target,
        "tags": ",".join(t.name for t in note.tags.all()),
        "reply_to": str(note.reply_to.uuid) if note.reply_to else None,
        "media_ref_uuid": str(note.media_ref_uuid) if note.media_ref_uuid else None,
    }
    for field in NOTE_FILES:
        stored: FieldFile = getattr(note, field)
        if stored:
            data[field] = bundle.add_file(stored)
    return data
