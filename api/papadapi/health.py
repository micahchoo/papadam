"""Is everything working? Answers for the administrator, in a few words."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypedDict, cast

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
from papadapi.archive.models import MediaStore
from papadapi.common.disk import LEAST_FREE, free_share
from papadapi.common.models import FileProof
from papadapi.common.permissions import visible_items
from papadapi.users.permissions import IsSuperUser

if TYPE_CHECKING:
    from collections.abc import Callable

    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

log = structlog.get_logger(__name__)

# So many things are named when something is wrong
NAMED = 5
# One night can be late; two are a problem
BACKUP_AGE = timedelta(hours=36)


class Item(TypedDict):
    # Empty when the administrator may not know it
    recording: str
    collection: str
    size: int
    link: str


class Answer(TypedDict, total=False):
    state: Literal["good", "bad", "off"]  # off: nobody has set it up
    number: int
    at: str
    items: list[Item]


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
    free = free_share()
    state: Literal["good", "bad"] = "good" if free >= LEAST_FREE else "bad"
    return {"state": state, "number": int(free * 100)}


def _files() -> Answer:
    if not FileProof.objects.exists():
        return {"state": "off"}
    bad = FileProof.objects.exclude(state=FileProof.State.GOOD).count()
    count = bad or FileProof.objects.count()
    return {"state": "bad" if bad else "good", "number": count}


def _items(found: QuerySet[MediaStore], admin: User) -> list[Item]:
    """A closed collection stays closed: of it, only its name and the size."""
    seen = set(
        MediaStore.objects.filter(visible_items(admin), pk__in=found.values("pk"))
        .values_list("pk", flat=True)
    )
    return [
        {
            "recording": m.name if m.pk in seen else "",
            "collection": m.group.name,
            "size": m.orig_size,
            "link": f"/groups/{m.group.pk}/media/{m.uuid}" if m.pk in seen else "",
        }
        for m in found.select_related("group")[:NAMED]
    ]


def _largest(admin: User) -> list[Item]:
    return _items(MediaStore.objects.order_by("-orig_size"), admin)


def _damaged(admin: User) -> list[Item]:
    bad = FileProof.objects.exclude(state=FileProof.State.GOOD).values("name")
    return _items(MediaStore.objects.filter(upload__in=bad).order_by("pk"), admin)


def _last_backup() -> dict[str, Any] | None:
    path = Path(settings.BACKUP_DIR) / "last.json"
    return json.loads(path.read_text()) if path.exists() else None


def _not_saved(admin: User) -> list[Item]:
    missing = (_last_backup() or {}).get("missing", [])
    return _items(MediaStore.objects.filter(upload__in=missing).order_by("pk"), admin)


# What to look at when it is bad
_ITEMS: dict[str, Callable[[User], list[Item]]] = {
    "disk": _largest,
    "files": _damaged,
    "backup": _not_saved,
}


def _email() -> Answer:
    return {"state": "good" if settings.EMAIL_HOST else "off"}


def _backup() -> Answer:
    if not settings.BACKUP_DIR:
        return {"state": "off"}
    last = _last_backup()
    if last is None:
        return {"state": "bad"}
    fresh = timezone.now() - datetime.fromisoformat(last["at"]) < BACKUP_AGE
    if fresh and last.get("missing"):
        return {"state": "bad", "at": last["at"], "number": len(last["missing"])}
    return {"state": "good" if last["ok"] and fresh else "bad", "at": last["at"]}


_CHECKS: dict[str, Callable[[], Answer]] = {
    "storage": _storage,
    "worker": _worker,
    "conversions": _conversions,
    "disk": _disk,
    "files": _files,
    "backup": _backup,
    "email": _email,
}


def _answer(name: str, admin: User) -> Answer:
    try:
        answer = _CHECKS[name]()
        if answer["state"] == "bad" and name in _ITEMS:
            answer["items"] = _ITEMS[name](admin)
        return answer
    except Exception as exc:  # noqa: BLE001 — whatever is wrong with it, it does not work
        log.error("health_check_failed", check=name, error=str(exc))
        return {"state": "bad"}


def bad_parts() -> list[str]:
    """Only the names of what does not work: no recording, no collection."""

    def state(name: str) -> str:
        try:
            return _CHECKS[name]()["state"]
        except Exception as exc:  # noqa: BLE001 — it does not work
            log.error("health_check_failed", check=name, error=str(exc))
            return "bad"

    return [name for name in _CHECKS if state(name) == "bad"]


class HealthReportView(APIView):
    permission_classes = [IsSuperUser]

    def get(self, request: Request) -> Response:
        admin = cast("User", request.user)
        return Response([{"name": n, **_answer(n, admin)} for n in _CHECKS])
