"""When a recording is converted for playback, and when that must be tried again."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from django.db.models import Q
from django.utils import timezone
from redis.exceptions import RedisError

from papadapi.archive.models import MediaStore
from papadapi.queue import enqueue_after

if TYPE_CHECKING:
    from datetime import datetime

    from django.db.models import QuerySet

_S = MediaStore.ProcessingStatus
_JOBS = {"video": "convert_to_hls", "audio": "convert_to_hls_audio"}
_FAILED = {_S.PROCESSING_ERROR, _S.STREAM_UPLOAD_ERROR}
# A film may run for six hours. After seven it is dead: the worker was stopped.
_STUCK_AFTER = timedelta(hours=7)
# It can wait long behind other films, but the queue drops a job after a day.
# Before that, to try again would convert it twice.
_DROPPED_AFTER = timedelta(hours=25)


def start_conversion(media: MediaStore) -> str | None:
    """Queue the work and return the job id.

    None for a picture or a document, and when the queue is away.
    """
    job = _JOBS.get(media.file_extension.split("/")[0])
    media.media_processing_status = _S.YET_TO_PROCESS if job else _S.MEDIA_UNKNOWN
    # Only this, so that an edit since *media* was read stays. The time too: a
    # conversion that is stuck is known by it.
    media.save(update_fields=["media_processing_status", "updated_at"])
    if job is None:
        return None
    try:
        return enqueue_after(job, media.pk, "/tmp/upload/", delay=1)  # noqa: S108
    except (OSError, RedisError):
        # The recording is safe. Now its page offers to try again, and the health
        # page counts it.
        media.media_processing_status = _S.PROCESSING_ERROR
        media.save(update_fields=["media_processing_status", "updated_at"])
        return None


def _latest() -> tuple[datetime, datetime]:
    """Who waits, and who is at work, since before these is stuck."""
    now = timezone.now()
    return now - _DROPPED_AFTER, now - _STUCK_AFTER


def conversion_failed(media: MediaStore) -> bool:
    if media.stream_name or media.file_extension.split("/")[0] not in _JOBS:
        return False
    if media.media_processing_status in _FAILED:
        return True
    if media.media_processing_status == _S.STREAM_COMPLETED:
        return False
    waits, works = _latest()
    waiting = media.media_processing_status == _S.YET_TO_PROCESS
    return media.updated_at < (waits if waiting else works)


def failed_conversions() -> QuerySet[MediaStore]:
    """The rule of ``conversion_failed`` for a query."""
    made = Q(file_extension__startswith="audio/") | Q(
        file_extension__startswith="video/"
    )
    waits, works = _latest()
    stuck = Q(
        media_processing_status=_S.YET_TO_PROCESS, updated_at__lt=waits
    ) | Q(updated_at__lt=works) & ~Q(
        media_processing_status__in=(_S.YET_TO_PROCESS, _S.STREAM_COMPLETED)
    )
    return MediaStore.objects.filter(
        made,
        Q(media_processing_status__in=_FAILED) | stuck,
        stream_name="",
        is_delete=False,
    )


def without_stream() -> QuerySet[MediaStore]:
    """Also those from before the player used the streams."""
    return MediaStore.objects.filter(stream_name="", is_delete=False).exclude(
        media_processing_status=_S.MEDIA_UNKNOWN
    )
