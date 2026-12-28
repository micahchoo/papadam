"""The new version: what is in it, and the wish of the administrator to have it.

The site has no power over its own programs. It leaves a wish in Redis, and
``scripts/update.sh`` outside of the containers reads it. So a person who breaks into
the site can at most start an update to the version that its owner publishes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import redis
from django.conf import settings
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.users.permissions import IsSuperUser

if TYPE_CHECKING:
    from rest_framework.request import Request

# The same names as in scripts/update.sh
KEY = "papadam:update"
_BUSY = {"backup", "updating"}


class WishForm(serializers.Serializer):
    wish = serializers.ChoiceField(["look", "update"])


def _store() -> redis.Redis:
    store = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return cast("redis.Redis", store)


def _state(store: redis.Redis) -> dict[str, object]:
    told = cast("dict[str, str]", store.hgetall(KEY))
    return {
        "ready": bool(store.exists(f"{KEY}:alive")),
        "wish": store.get(f"{KEY}:wish") or "",
        "state": told.get("state", ""),
        "at": int(told.get("at") or 0),
        "version": told.get("version", ""),
        "count": int(told.get("count") or 0),
        "news": [n for n in told.get("news", "").splitlines() if n],
    }


class UpdateView(APIView):
    permission_classes = [IsSuperUser]

    def get(self, request: Request) -> Response:
        with _store() as store:
            return Response(_state(store))

    def post(self, request: Request) -> Response:
        form = WishForm(data=request.data)
        form.is_valid(raise_exception=True)
        with _store() as store:
            now = _state(store)
            if not now["ready"] or now["state"] in _BUSY:
                return Response(now, status=status.HTTP_409_CONFLICT)
            # A wish that nobody read must not start an update days later
            store.set(f"{KEY}:wish", form.validated_data["wish"], ex=600)
            return Response(_state(store), status=status.HTTP_202_ACCEPTED)
