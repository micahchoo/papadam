"""Is everything working? Answers for the administrator, in a few words."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypedDict

import redis.asyncio as aioredis
import structlog
from arq.constants import default_queue_name, health_check_key_suffix
from asgiref.sync import async_to_sync
from django.conf import settings
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.conversion import failed_conversions
from papadapi.users.permissions import IsSuperUser

if TYPE_CHECKING:
    from collections.abc import Callable

    from rest_framework.request import Request

log = structlog.get_logger(__name__)

LEAST_FREE = 0.1
# One night can be late; two are a problem
BACKUP_AGE = timedelta(hours=36)


class Answer(TypedDict, total=False):
    state: Literal["good", "bad", "off"]  # off: nobody has set it up
    number: int
    at: str


def _storage() -> Answer:
    default_storage.exists("health")  # raises when the storage is away
    return {"state": "good"}


def _worker() -> Answer:
    async def ask() -> tuple[bool, int]:
        async with aioredis.from_url(settings.REDIS_URL) as redis:
            alive = await redis.exists(default_queue_name + health_check_key_suffix)
            return bool(alive), int(await redis.zcard(default_queue_name))

    alive, waiting = async_to_sync(ask)()
    return {"state": "good" if alive else "bad", "number": waiting}


def _conversions() -> Answer:
    failed = failed_conversions().count()
    return {"state": "bad" if failed else "good", "number": failed}


def _disk() -> Answer:
    disk = shutil.disk_usage("/")
    free = disk.free / disk.total
    state: Literal["good", "bad"] = "good" if free >= LEAST_FREE else "bad"
    return {"state": state, "number": int(free * 100)}


def _email() -> Answer:
    return {"state": "good" if settings.EMAIL_HOST else "off"}


def _backup() -> Answer:
    if not settings.BACKUP_DIR:
        return {"state": "off"}
    path = Path(settings.BACKUP_DIR) / "last.json"
    if not path.exists():
        return {"state": "bad"}
    last = json.loads(path.read_text())
    fresh = timezone.now() - datetime.fromisoformat(last["at"]) < BACKUP_AGE
    return {"state": "good" if last["ok"] and fresh else "bad", "at": last["at"]}


_CHECKS: dict[str, Callable[[], Answer]] = {
    "storage": _storage,
    "worker": _worker,
    "conversions": _conversions,
    "disk": _disk,
    "backup": _backup,
    "email": _email,
}


def _answer(name: str) -> Answer:
    try:
        return _CHECKS[name]()
    except Exception as exc:  # noqa: BLE001 — whatever is wrong with it, it does not work
        log.error("health_check_failed", check=name, error=str(exc))
        return {"state": "bad"}


class HealthReportView(APIView):
    permission_classes = [IsSuperUser]

    def get(self, request: Request) -> Response:
        return Response([{"name": name, **_answer(name)} for name in _CHECKS])
