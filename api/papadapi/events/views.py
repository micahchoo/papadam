"""
events/views.py — ARQ job status polling endpoint.

Clients poll GET /api/v1/events/jobs/<job_id>/ to track background task
progress.  The view returns current status without streaming; the UI polls
at ~2 s intervals.  When ARQ async workers are fully migrated (Phase 2),
this can be upgraded to SSE or WebSocket.
"""

import structlog
from asgiref.sync import async_to_sync
from django.conf import settings
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

log = structlog.get_logger(__name__)

# ARQ is an optional runtime dependency — tests mock it out.
try:
    import redis.asyncio as aioredis
    from arq.jobs import Job, JobStatus

    ARQ_AVAILABLE = True
except ImportError:  # pragma: no cover
    ARQ_AVAILABLE = False


async def _fetch_job_status(job_id: str) -> str:
    """Return the ARQ job status string or 'not_found'."""
    # One connection for each question: every request has its own event loop, and
    # a shared connection belongs to a loop that is already closed.
    async with aioredis.from_url(settings.REDIS_URL) as redis:
        job = Job(job_id, redis)
        js = await job.status()
        if js is JobStatus.complete:
            # arq also calls a job complete when it ended with an error
            info = await job.result_info()
            if info and not info.success:
                return "failed"
    return js.value  # e.g. "queued", "in_progress", "complete", "not_found"


class JobStatusView(APIView):
    """
    GET /api/v1/events/jobs/<job_id>/

    Returns the current status of an ARQ background job.

    Response shape:
        {"job_id": "...", "status": "queued|in_progress|complete|not_found|failed"}
    """

    def get(self, request: Request, job_id: str) -> Response:
        if not ARQ_AVAILABLE:
            log.warning("arq_not_available")
            return Response(
                {"detail": "Background task system unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            job_status = async_to_sync(_fetch_job_status)(job_id)
        except Exception as exc:  # noqa: BLE001 — external Redis call; nobody knows the state now
            log.error("job_status_fetch_failed", job_id=job_id, error=str(exc))
            return Response(
                {"detail": "The state of the job is not known now. Ask again."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        http_status = (
            status.HTTP_404_NOT_FOUND
            if job_status == "not_found"
            else status.HTTP_200_OK
        )
        return Response({"job_id": job_id, "status": job_status}, status=http_status)
