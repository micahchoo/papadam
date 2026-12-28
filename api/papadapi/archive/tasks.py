"""
archive/tasks.py — ARQ background tasks for the archive app.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

from papadapi.archive.models import MediaStore
from papadapi.common.ffmpeg import (
    MAIN_PLAYLIST,
    ConversionError,
    audio_streams,
    sound_shape,
    video_streams,
)
from papadapi.common.storage import internal_url, upload_hls_folder

log = structlog.get_logger(__name__)

_S = MediaStore.ProcessingStatus


# ── helpers ───────────────────────────────────────────────────────────────────


async def _set_status(media: MediaStore, status: str) -> None:
    """Async helper: update media_processing_status and persist."""
    media.media_processing_status = status
    await media.asave(update_fields=["media_processing_status"])


async def _convert(
    media_id: int,
    output_folder: str,
    make_streams: Callable[[str, str], Awaitable[None]],
) -> None:
    """Make the streams in a local folder, then store them.

    Any failure ends as PROCESSING_ERROR. Without that, a recording shows
    "started" for ever and nobody learns that something went wrong.
    """
    m = await MediaStore.objects.aget(id=media_id)
    await _set_status(m, _S.PROCESSING_STARTED)
    folder = os.path.join(output_folder, str(m.uuid))
    try:
        await asyncio.to_thread(os.makedirs, folder, exist_ok=True)
        await make_streams(internal_url(m.upload), folder)
    except Exception as exc:
        await _set_status(m, _S.PROCESSING_ERROR)
        log.error("conversion_failed", media_id=media_id, error=str(exc))
        raise
    await _store(m, folder)
    await _draw(m)


async def _draw(m: MediaStore) -> None:
    """Without its shape a recording still plays, so a failure stops nothing."""
    try:
        m.sound_shape = await sound_shape(internal_url(m.upload))
    except (OSError, subprocess.CalledProcessError, ConversionError) as exc:
        log.warning("sound_not_drawn", media_id=m.pk, error=str(exc))
        return
    await m.asave(update_fields=["sound_shape"])


async def _store(m: MediaStore, folder: str) -> None:
    """In the same job as the conversion: a finished job is ready to play."""
    await _set_status(m, _S.STREAM_UPLOADING)
    prefix = f"stream/{m.uuid}/"
    try:
        await upload_hls_folder(folder, prefix)
    except Exception as exc:
        await _set_status(m, _S.STREAM_UPLOAD_ERROR)
        log.error("stream_upload_failed", media_id=m.pk, error=str(exc))
        raise
    m.stream_name = f"{prefix}{MAIN_PLAYLIST}"
    await m.asave(update_fields=["stream_name"])
    await _set_status(m, _S.STREAM_COMPLETED)


# ── tasks ─────────────────────────────────────────────────────────────────────


async def delete_media_post_schedule(ctx: dict, media_id: int) -> None:
    """ARQ task: hard-delete a MediaStore row that is still deleted.

    Only for jobs that were queued before the bin (common/bin.py) existed.
    """
    deleted, _ = await MediaStore.objects.filter(
        id=media_id, is_delete=True
    ).adelete()
    if deleted:
        log.info("media_deleted", media_id=media_id)
    else:
        log.warning("media_delete_noop", media_id=media_id, reason="already_gone")


async def convert_to_hls(ctx: dict, media_id: int, output_folder: str) -> None:
    """ARQ task: transcode a video upload to adaptive HLS streams."""
    await _convert(media_id, output_folder, video_streams)


async def convert_to_hls_audio(ctx: dict, media_id: int, output_folder: str) -> None:
    """ARQ task: transcode an audio upload to adaptive HLS streams."""
    await _convert(media_id, output_folder, audio_streams)


async def draw_sound(ctx: dict, media_id: int) -> None:
    """ARQ task: for a recording that was converted before shapes existed."""
    await _draw(await MediaStore.objects.aget(id=media_id))


async def upload_to_storage(ctx: dict, media_id: int, folder_path: str) -> None:
    """ARQ task: only for jobs from when the upload was a job of its own."""
    await _store(await MediaStore.objects.aget(id=media_id), folder_path)
