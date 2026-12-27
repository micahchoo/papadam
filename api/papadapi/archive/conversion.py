"""When a recording is converted for playback, and when that must be tried again."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from django.utils import timezone

from papadapi.archive.models import MediaStore
from papadapi.queue import enqueue_after

if TYPE_CHECKING:
    from django.db.models import QuerySet

_S = MediaStore.ProcessingStatus
_JOBS = {"video": "convert_to_hls", "audio": "convert_to_hls_audio"}
_FAILED = {_S.PROCESSING_ERROR, _S.STREAM_UPLOAD_ERROR}
# A job may run for one hour. After two it is dead: the worker was stopped.
_STUCK_AFTER = timedelta(hours=2)


def start_conversion(media: MediaStore) -> str | None:
    """Queue the work and return the job id; None for a picture or a document."""
    job = _JOBS.get(media.file_extension.split("/")[0])
    media.media_processing_status = _S.YET_TO_PROCESS if job else _S.MEDIA_UNKNOWN
    media.save()
    if job is None:
        return None
    return enqueue_after(job, media.pk, "/tmp/upload/", delay=1)  # noqa: S108


def conversion_failed(media: MediaStore) -> bool:
    if media.stream_name or media.file_extension.split("/")[0] not in _JOBS:
        return False
    if media.media_processing_status in _FAILED:
        return True
    return (
        media.media_processing_status != _S.STREAM_COMPLETED
        and media.updated_at < timezone.now() - _STUCK_AFTER
    )


def without_stream() -> QuerySet[MediaStore]:
    """Also those from before the player used the streams."""
    return MediaStore.objects.filter(stream_name="", is_delete=False).exclude(
        media_processing_status=_S.MEDIA_UNKNOWN
    )
