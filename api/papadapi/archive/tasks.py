"""
archive/tasks.py — ARQ background tasks for the archive app.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import subprocess
import tempfile
from typing import TYPE_CHECKING

import structlog
from arq import Retry
from asgiref.sync import sync_to_async
from django.utils import timezone

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from datetime import date
    from uuid import UUID

    from django.db.models import QuerySet

from papadapi.archive import telegram, whatsapp
from papadapi.archive.from_link import fetch_link
from papadapi.archive.models import MediaStore
from papadapi.archive.play_lists import make_programme
from papadapi.archive.versions import make_clean, make_faceless, make_hidden
from papadapi.common.bin import erase_at_once
from papadapi.common.ffmpeg import (
    MAIN_PLAYLIST,
    ConversionError,
    audio_streams,
    sound_shape,
    video_streams,
)
from papadapi.common.long_work import MEDIA
from papadapi.common.storage import internal_url, upload_hls_folder

log = structlog.get_logger(__name__)

_S = MediaStore.ProcessingStatus

# So many seconds ffmpeg may work. The queue gives the job more; see worker.py
FILM_TIME = 6 * 3600
SOUND_TIME = 3600

# ffmpeg takes about 600 MB and every processor for one film
_one_film = asyncio.Lock()


def open_due(today: date | None = None) -> int:
    """Open the recordings whose day has come. save() takes the notes along."""
    today = today or timezone.localdate()
    due = MediaStore.objects.filter(opens_on__lte=today, is_delete=False)
    count = 0
    for media in due:
        media.is_public, media.opens_on = True, None
        media.save(update_fields=["is_public", "opens_on"])
        log.info("recording_opened", uuid=str(media.uuid))
        count += 1
    return count


async def open_hourly(ctx: dict) -> int:
    """Each hour and not at midnight only: the worker can be off at midnight."""
    return await sync_to_async(open_due)()


# ── helpers ───────────────────────────────────────────────────────────────────


def _with_this_file(media: MediaStore) -> QuerySet[MediaStore]:
    """The recording and its copies: they share the file, and a copy has no job of its
    own."""
    if not media.upload:  # an empty name would find everything without a file
        return MediaStore.objects.filter(pk=media.pk)
    return MediaStore.objects.filter(upload=media.upload.name)


async def _set_status(media: MediaStore, status: str, **more: str) -> int:
    """Return how many recordings waited for this.

    The time too: a conversion that is stuck is known by it."""
    return await _with_this_file(media).filter(stream_name="").aupdate(
        media_processing_status=status, updated_at=timezone.now(), **more
    )


async def _convert(
    media_id: int,
    output_folder: str,
    make_streams: Callable[[str, str], Awaitable[None]],
    seconds: float,
) -> None:
    """Make the streams in a local folder, then store them.

    Any failure ends as PROCESSING_ERROR. Without that, a recording shows
    "started" for ever and nobody learns that something went wrong.
    """
    m = await MediaStore.objects.aget(id=media_id)
    if m.stream_name:  # it came with the conversion of a copy
        return
    await _set_status(m, _S.PROCESSING_STARTED)
    # The end of this block removes the folder, also after a failure
    with contextlib.ExitStack() as at_end:
        try:
            await asyncio.to_thread(os.makedirs, output_folder, exist_ok=True)
            folder = at_end.enter_context(
                tempfile.TemporaryDirectory(
                    prefix=f"{m.uuid}-", dir=output_folder, ignore_cleanup_errors=True
                )
            )
            async with asyncio.timeout(seconds):
                await make_streams(internal_url(m.upload), folder)
        except Exception as exc:
            await _set_status(m, _S.PROCESSING_ERROR)
            why = str(exc) or type(exc).__name__  # TimeoutError has no words
            log.error("conversion_failed", media_id=media_id, error=why)
            raise
        await _store(m, folder)
    await _draw(m)


async def _draw(m: MediaStore) -> None:
    """Without its shape a recording still plays, so a failure stops nothing."""
    try:
        shape = await sound_shape(internal_url(m.upload))
    except (OSError, subprocess.CalledProcessError, ConversionError) as exc:
        log.warning("sound_not_drawn", media_id=m.pk, error=str(exc))
        return
    await _with_this_file(m).aupdate(sound_shape=shape)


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
    name = f"{prefix}{MAIN_PLAYLIST}"
    if not await _set_status(m, _S.STREAM_COMPLETED, stream_name=name):
        # All of them are gone. Nobody else would ever erase this stream
        await sync_to_async(erase_at_once)(prefix)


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
    """ARQ task: transcode a video upload to adaptive HLS streams.

    One film at a time. The next one goes back to the queue: to wait here would
    use up its time, and hold a place that a sound could have.
    """
    if _one_film.locked():
        raise Retry(defer=30)
    async with _one_film:
        await _convert(media_id, output_folder, video_streams, FILM_TIME)


async def convert_to_hls_audio(ctx: dict, media_id: int, output_folder: str) -> None:
    """ARQ task: transcode an audio upload to adaptive HLS streams."""
    await _convert(media_id, output_folder, audio_streams, SOUND_TIME)


async def draw_sound(ctx: dict, media_id: int) -> None:
    """ARQ task: for a recording that was converted before shapes existed."""
    await _draw(await MediaStore.objects.aget(id=media_id))


async def upload_to_storage(ctx: dict, media_id: int, folder_path: str) -> None:
    """ARQ task: only for jobs from when the upload was a job of its own."""
    await _store(await MediaStore.objects.aget(id=media_id), folder_path)


async def clean_sound_task(ctx: dict, media_id: int) -> None:
    """ARQ task: a second version of the sound with less wind and hum."""
    await MEDIA.run(make_clean, media_id)


async def programme_task(ctx: dict, list_id: int) -> None:
    """ARQ task: a list of recordings as one file for a radio station."""
    await MEDIA.run(make_programme, list_id)


async def fetch_link_task(
    ctx: dict, new: str, person_id: UUID, group_id: int, name: str, url: str
) -> None:
    """ARQ task: a recording from an address on the internet."""
    await MEDIA.run(fetch_link, new, person_id, group_id, name, url)


async def hide_voice_task(
    ctx: dict, media_id: int, new: str, by: UUID, name: str, public: bool
) -> None:
    """ARQ task: a new recording in which nobody can know the voice."""
    await MEDIA.run(make_hidden, media_id, new, by, name, public)


async def hide_faces_task(
    ctx: dict,
    media_id: int,
    new: str,
    by: UUID,
    name: str,
    public: bool,
    areas: list[list[float | None]],
) -> None:
    """ARQ task: a new photo or video in which some faces cannot be seen."""
    await MEDIA.run(make_faceless, media_id, new, by, name, public, areas)


async def telegram_often(ctx: dict) -> None:
    await sync_to_async(telegram.fetch_new)()


async def whatsapp_task(ctx: dict, message: dict) -> None:
    await sync_to_async(whatsapp.receive)(message)
