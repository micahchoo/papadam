"""
annotate/tasks.py — ARQ background tasks for the annotate app.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from typing import TYPE_CHECKING

import structlog
from asgiref.sync import sync_to_async

from papadapi.annotate.models import Annotation
from papadapi.common.bin import erase_at_once
from papadapi.common.ffmpeg import one_audio_stream, one_video_stream
from papadapi.common.storage import internal_url, upload_hls_folder

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

log = structlog.get_logger(__name__)


# ── ARQ tasks ─────────────────────────────────────────────────────────────────


async def delete_annotate_post_schedule(ctx: dict, annotation_id: int) -> None:
    """ARQ task: hard-delete an Annotation row that is still deleted.

    Only for jobs that were queued before the bin (common/bin.py) existed.
    """
    deleted, _ = await Annotation.objects.filter(
        id=annotation_id, is_delete=True
    ).adelete()
    if deleted:
        log.info("annotation_deleted", annotation_id=annotation_id)
    else:
        log.warning("annotation_delete_noop", annotation_id=annotation_id,
                    reason="already_gone")


async def _to_hls(
    annotation_id: int,
    field: str,
    kind: str,
    make_stream: Callable[[str, str], Awaitable[None]],
) -> None:
    """Replace the raw file of a note by an HLS stream, which plays everywhere.

    When ffmpeg fails, the note keeps its raw file: many browsers can play it.
    """
    annotation = await Annotation.objects.aget(id=annotation_id)
    raw = getattr(annotation, field)
    if not raw or not raw.name:
        log.warning("transcode_noop", annotation_id=annotation_id, reason="no_file")
        return
    raw_name = raw.name
    # A new name each time. A browser that kept the old sound of this note
    # would otherwise play it instead of the new one.
    playlist = f"{uuid.uuid4().hex[:8]}_.m3u8"
    prefix = f"annotate/{kind}/{annotation_id}/"
    with tempfile.TemporaryDirectory(prefix="papadam-note-") as folder:
        try:
            await make_stream(internal_url(raw), os.path.join(folder, playlist))
        except Exception as exc:
            log.error("transcode_failed", annotation_id=annotation_id, error=str(exc))
            raise
        await upload_hls_folder(folder, prefix)

    # Whoever has this file now: its author may have replaced it, and a copy of the
    # recording may have come, whose notes share the file and have no job of their own
    replaced = await Annotation.objects.filter(**{field: raw_name}).aupdate(
        **{field: prefix + playlist}
    )
    if replaced:
        await sync_to_async(erase_at_once)(raw_name)
    log.info("transcode_done", annotation_id=annotation_id, used=bool(replaced))


async def transcode_annotation_audio(ctx: dict, annotation_id: int) -> None:
    """ARQ task: convert the sound of a note."""
    await _to_hls(annotation_id, "annotation_audio", "audio", one_audio_stream)


async def transcode_annotation_video(ctx: dict, annotation_id: int) -> None:
    """ARQ task: convert the video of a note."""
    await _to_hls(annotation_id, "annotation_video", "video", one_video_stream)
