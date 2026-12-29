"""
papadam ARQ worker

Replaces Huey. All background tasks are registered here.
Run with: python -m arq papadapi.worker.WorkerSettings
"""

import os

import structlog
from arq.connections import RedisSettings
from arq.cron import cron
from arq.worker import func
from asgiref.sync import sync_to_async

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "papadapi.config.production")
os.environ.setdefault("DJANGO_CONFIGURATION", "Production")

# Django must be set up before importing models/tasks
import configurations

configurations.setup()

log = structlog.get_logger()


# ── Task functions (imported after Django setup) ──────────────────────────────

from django.conf import settings  # noqa: E402
from django.db import close_old_connections  # noqa: E402

from papadapi.annotate.tasks import (  # noqa: E402
    delete_annotate_post_schedule,
    transcode_annotation_audio,
    transcode_annotation_video,
)
from papadapi.archive.tasks import (  # noqa: E402
    FILM_TIME,
    SOUND_TIME,
    clean_sound_task,
    convert_to_hls,
    convert_to_hls_audio,
    delete_media_post_schedule,
    draw_sound,
    fetch_link_task,
    hide_faces_task,
    hide_voice_task,
    open_hourly,
    programme_task,
    telegram_often,
    upload_to_storage,
    whatsapp_task,
)
from papadapi.common.tasks import (  # noqa: E402
    back_up_nightly,
    erase_daily,
    prove_nightly,
)
from papadapi.importexport.sync import sync_hourly, sync_task  # noqa: E402
from papadapi.importexport.tasks import (  # noqa: E402
    export_request_task,
    import_request_task,
)

# To store what ffmpeg made. When the queue itself ends a job, the job cannot say that
# it failed: a stop of the worker looks the same, and then the job runs again.
_STORE_TIME = 3600


async def startup(ctx: dict) -> None:
    log.info("arq_worker_started")


async def shutdown(ctx: dict) -> None:
    log.info("arq_worker_stopped")


async def before_job(ctx: dict) -> None:
    """What Django does before each request. Without it, one restart of the database
    would make every later job fail."""
    await sync_to_async(close_old_connections)()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(
        os.environ.get("REDIS_URL", "redis://redis:6379/0")
    )
    functions = [
        delete_annotate_post_schedule,
        transcode_annotation_audio,
        transcode_annotation_video,
        delete_media_post_schedule,
        # A film of hours takes hours. Each look at whether it is its turn, twice a
        # minute, counts as a try.
        func(convert_to_hls, timeout=FILM_TIME + _STORE_TIME, max_tries=10_000),
        func(convert_to_hls_audio, timeout=SOUND_TIME + _STORE_TIME),
        upload_to_storage,
        draw_sound,
        func(clean_sound_task, timeout=3 * 3600, max_tries=1),
        func(programme_task, timeout=3 * 3600, max_tries=1),
        func(whatsapp_task, timeout=600, max_tries=1),
        func(fetch_link_task, timeout=3600, max_tries=1),
        func(hide_faces_task, timeout=4 * 3600, max_tries=1),
        func(hide_voice_task, timeout=3 * 3600, max_tries=1),
        # All the collections of a person can take hours
        func(export_request_task, timeout=6 * 3600),
        import_request_task,
        func(sync_task, timeout=6 * 3600, max_tries=1),
    ]
    cron_jobs = [
        # The first backup copies every file, which can take hours
        cron(back_up_nightly, hour=1, minute=0, timeout=6 * 3600, max_tries=1),
        cron(erase_daily, hour=3, minute=0),
        # The first night reads every file
        cron(prove_nightly, hour=4, minute=0, timeout=6 * 3600, max_tries=1),
        cron(open_hourly, minute=5),
        cron(sync_hourly, minute=35, timeout=6 * 3600, max_tries=1),
    ]
    if settings.TELEGRAM_BOT_TOKEN:
        cron_jobs.append(
            cron(telegram_often, second=set(range(0, 60, 10)), max_tries=1)
        )
    on_startup = startup
    on_shutdown = shutdown
    on_job_start = before_job
    max_jobs = 4
    health_check_interval = 60  # health.py looks for this sign of life
    job_timeout = 3600      # 1 hour max per job (HLS transcoding can be slow)
    keep_result = 3600      # keep job results for 1 hour
    retry_jobs = True
    max_tries = 3
