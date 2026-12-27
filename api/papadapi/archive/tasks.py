"""
archive/tasks.py — ARQ background tasks for the archive app.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

from django.conf import settings
from minio.error import S3Error

from papadapi.archive.models import MediaStore
from papadapi.common.ffmpeg import audio_streams, video_streams
from papadapi.common.storage import (
    extract_minio_domain,
    internal_url,
    minio_client,
)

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
    """Make the streams in a local folder, then queue their upload.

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
    await _set_status(m, _S.PROCESSING_COMPLETED)

    from papadapi.queue import enqueue_after  # local import to avoid circular

    enqueue_after("upload_to_storage", media_id, folder, delay=10)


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


async def upload_to_storage(ctx: dict, media_id: int, folder_path: str) -> None:
    """ARQ task: upload a local HLS folder to MinIO/S3 object storage."""
    m = await MediaStore.objects.aget(id=media_id)
    await _set_status(m, _S.STREAM_UPLOADING)

    client = minio_client(
        extract_minio_domain(settings.AWS_S3_ENDPOINT_URL),
        settings.AWS_ACCESS_KEY_ID,
        settings.AWS_SECRET_ACCESS_KEY,
    )
    target_prefix = f"stream/{m.uuid}/"
    bucket = settings.AWS_STORAGE_BUCKET_NAME
    is_error = False

    def _upload_all() -> bool:
        """Synchronous upload loop — runs in a thread pool."""
        error = False
        for root, _, files in os.walk(folder_path):
            for fname in files:
                local_path = os.path.join(root, fname)
                rel_path = os.path.relpath(local_path, folder_path)
                remote_path = os.path.join(target_prefix, rel_path).replace("\\", "/")
                try:
                    client.fput_object(bucket, remote_path, local_path)
                    log.info(
                        "storage_upload_complete",
                        local=local_path,
                        remote=remote_path,
                    )
                    os.remove(local_path)
                except S3Error as exc:
                    error = True
                    log.error("storage_upload_failed", local=local_path, error=str(exc))
        return error

    is_error = await asyncio.to_thread(_upload_all)

    if not is_error:
        await _set_status(m, _S.STREAM_COMPLETED)
    else:
        await _set_status(m, _S.STREAM_UPLOAD_ERROR)
