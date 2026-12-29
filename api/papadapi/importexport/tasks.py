"""Background jobs for export and import. The worker runs them.

Each job ends with ``is_complete``. ``is_authorized`` says whether it worked,
and ``detail`` holds one of the words below for the screen to explain.
"""

from __future__ import annotations

from tempfile import TemporaryFile
from typing import TYPE_CHECKING, Any
from zipfile import ZipFile

import structlog
from django.core.files import File
from django.db import transaction

from papadapi.annotate.models import Annotation
from papadapi.archive.conversion import start_conversion
from papadapi.archive.models import MediaStore
from papadapi.common.bin import erase_at_once
from papadapi.common.long_work import in_thread
from papadapi.common.models import Group
from papadapi.common.permissions import role_in, user_can_access_group, user_can_read
from papadapi.importexport.beside import describe_things, describe_to_do
from papadapi.importexport.bundle import (
    BadBundleError,
    BundleReader,
    BundleWriter,
    describe_group,
    describe_notes,
    describe_recording,
)
from papadapi.importexport.folders import write_folders
from papadapi.importexport.importing import Importer
from papadapi.importexport.models import IERequest
from papadapi.queue import enqueue_after

if TYPE_CHECKING:
    from collections.abc import Callable

log = structlog.get_logger(__name__)

DONE = "done"
GONE = "gone"
NOT_ALLOWED = "not_allowed"
BAD_FILE = "bad_file"
FAILED = "failed"


class _StopError(Exception):
    """End the job with a word that the person can understand."""


def _finish(request_id: int, work: Callable[[IERequest], None]) -> bool:
    request = IERequest.objects.get(id=request_id)
    if request.is_complete:  # the queue may run a job twice
        return True
    try:
        work(request)
        request.is_authorized, request.detail = True, DONE
    except _StopError as stop:
        request.detail = str(stop)
    except BadBundleError as exc:
        log.warning("import_bad_file", request_id=request_id, reason=str(exc))
        request.detail = BAD_FILE
    except (Group.DoesNotExist, MediaStore.DoesNotExist, Annotation.DoesNotExist):
        request.detail = GONE
    except Exception:
        # Otherwise the screen would say "waiting" for ever
        log.exception("import_export_failed", request_id=request_id)
        request.detail = FAILED
    request.is_complete = True
    if not IERequest.objects.filter(pk=request.pk).exists():
        # The account was deleted while the job ran, so nobody can find the file
        erase_at_once(request.requested_file.name)
        return False
    request.save()
    return request.is_authorized


# ── Export ────────────────────────────────────────────────────────────────────


def _export_sync(request_id: int) -> bool:
    return _finish(request_id, _export)


def _export(request: IERequest) -> None:
    kind, target = request.ie_metadata["type"], request.ie_metadata.get("id")
    person = request.requested_by
    if kind == "folders":
        _export_folders(request, target)
        return
    with TemporaryFile() as file:
        bundle = BundleWriter(file)
        data: dict[str, Any] = {}
        if kind == "group":
            group = Group.objects.get(id=target)
            if role_in(person, group) is None:
                raise _StopError(NOT_ALLOWED)
            recordings = MediaStore.objects.filter(group=group, is_delete=False)
            # What describe_recording reads, so that it does not ask for each one
            recordings = recordings.select_related("group").prefetch_related(
                "tags", "spoken"
            )
            data["group"] = describe_group(group, bundle)
            data["things"] = describe_things(group, bundle)
            data["to_do"] = describe_to_do(group, bundle)
            data["archive"] = {
                str(m.world_id): describe_recording(m, bundle, person)
                for m in recordings.order_by("id")
                if m.upload
            }
        else:
            note = (
                Annotation.objects.get(uuid=target, is_delete=False)
                if kind == "annotation"
                else None
            )
            media = MediaStore.objects.get(
                uuid=note.media_reference_id if note else target, is_delete=False
            )
            if not user_can_read(person, media.group, media.is_public):
                raise _StopError(NOT_ALLOWED)
            data["archive"] = (
                {"annotation": describe_notes([note], bundle)}
                if note
                else {str(media.world_id): describe_recording(media, bundle, person)}
            )
        bundle.close(data)
        file.seek(0)
        request.requested_file.save(f"{request.request_id}.tar", File(file), save=False)


def _export_folders(request: IERequest, target: str | int | None) -> None:
    """One collection of the person, or all of them, for a computer without papad."""
    groups = Group.objects.filter(users=request.requested_by)
    if target:
        groups = groups.filter(id=target)
    if not groups.exists():
        raise _StopError(NOT_ALLOWED)
    with TemporaryFile() as file:
        # Stored, not compressed: sound and video do not get smaller
        with ZipFile(file, "w") as box:
            write_folders(
                groups.order_by("name", "id"),
                lambda name, path: box.write(path, name),
                request.requested_by,
            )
        file.seek(0)
        request.requested_file.save(f"{request.request_id}.zip", File(file), save=False)


# ── Import ────────────────────────────────────────────────────────────────────


def _import_sync(request_id: int) -> bool:
    return _finish(request_id, _import)


def _import(request: IERequest) -> None:
    scope, person = request.ie_metadata, request.requested_by
    with (
        request.requested_file.open("rb") as file,
        Importer.all_or_nothing(BundleReader(file), person) as importer,
    ):
        if scope["type"] == "group":
            importer.new_collection(scope)
        elif scope["type"] == "auto":
            importer.where_it_belongs()
        elif scope["type"] == "archive":
            group = Group.objects.get(id=scope["import_into_group"])
            if not user_can_access_group(person, group, is_safe_method=False):
                raise _StopError(NOT_ALLOWED)
            importer.recordings_into(group)
        else:
            media = MediaStore.objects.get(
                uuid=scope["import_for_media"], is_delete=False
            )
            if not user_can_access_group(person, media.group, is_safe_method=False):
                raise _StopError(NOT_ALLOWED)
            importer.notes_onto(media)
        transaction.on_commit(lambda: convert(importer))
    request.ie_metadata = {
        **scope,
        "new": len(importer.recordings),
        "new_notes": len(importer.notes),
        "new_beside": len(importer.beside),
        "known": importer.known,
    }


def convert(importer: Importer) -> None:
    """Prepare what arrived for playback, as an upload does."""
    jobs: list[tuple[str, tuple[object, ...]]] = []
    for media in importer.recordings:
        start_conversion(media)
    for note in importer.notes:
        if note.annotation_audio:
            jobs.append(("transcode_annotation_audio", (note.pk,)))
        if note.annotation_video:
            jobs.append(("transcode_annotation_video", (note.pk,)))
    for name, arguments in jobs:
        enqueue_after(name, *arguments, delay=1)


# ── ARQ entry points ──────────────────────────────────────────────────────────


async def export_request_task(ctx: dict, request_id: int) -> bool:
    """In a thread, because copying files would block the other jobs."""
    return await in_thread(_export_sync, request_id)


async def import_request_task(ctx: dict, request_id: int) -> bool:
    return await in_thread(_import_sync, request_id)
