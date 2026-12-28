"""Who added, changed or removed what in a collection.

Each view writes down what a person did. A hook on every saved row would also
write what the server does by itself, and it could not say who asked for it.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.models import Activity, Group
from papadapi.common.permissions import user_can_access_group, user_can_manage

if TYPE_CHECKING:
    from uuid import UUID

    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

SHOWN = 30
KEPT_DAYS = 365
# A person who corrects a name five times did one thing
_ONE_CHANGE = timedelta(hours=1)

Did = Activity.Did
Kind = Activity.Kind


def write_down(
    who: object,
    group: Group | None,
    did: str,
    kind: str,
    name: str,
    recording: UUID | str | None = None,
) -> None:
    """Remember it. *who* without an account is a guest."""
    if group is None:
        return
    person = cast("User", who) if getattr(who, "pk", None) else None
    row = {
        "group": group,
        "who": person,
        "did": did,
        "kind": kind,
        "recording": recording,
    }
    if did == Did.CHANGED and _just_now(**row).update(
        name=name[:200], at=timezone.now()
    ):
        return
    Activity.objects.create(**row, name=name[:200])


def write_down_changed(who: User, group: Group, names: dict[UUID, str]) -> None:
    """Like write_down, for many recordings that one person changed at once.

    *names* has the name of each recording. The trips to the database do not grow
    with their number.
    """
    row = {"group": group, "who": who, "did": Did.CHANGED, "kind": Kind.RECORDING}
    known = list(_just_now(**row, recording__in=names))
    for line in known:
        line.name = names[cast("UUID", line.recording)][:200]
        line.at = timezone.now()
    Activity.objects.bulk_update(known, ["name", "at"])
    new = names.keys() - {line.recording for line in known}
    Activity.objects.bulk_create(
        Activity(**row, recording=recording, name=name[:200])
        for recording, name in names.items()
        if recording in new
    )


def _just_now(**row: Any) -> QuerySet[Activity]:
    """The lines that a new change of the same thing refreshes."""
    return Activity.objects.filter(**row, at__gt=timezone.now() - _ONE_CHANGE)


def forget_old_activity() -> int:
    old = timezone.now() - timedelta(days=KEPT_DAYS)
    return Activity.objects.filter(at__lt=old).delete()[0]


class ActivityView(APIView):
    """For who may add: they also see the bin, so removed names are no news."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, group_id: int) -> Response:
        group = get_object_or_404(Group, pk=group_id)
        adds = user_can_access_group(request.user, group, is_safe_method=False)
        if not adds and not user_can_manage(request.user, group):
            self.permission_denied(request)
        found = Activity.objects.filter(group=group).select_related("who")
        before = request.GET.get("before", "")
        if before.isdecimal():
            found = found.filter(pk__lt=int(before))
        rows = list(found.order_by("-pk")[: SHOWN + 1])
        return Response(
            {
                "items": [self._row(a) for a in rows[:SHOWN]],
                "more": len(rows) > SHOWN,
            }
        )

    @staticmethod
    def _row(a: Activity) -> dict[str, Any]:
        return {
            "id": a.pk,
            "who": a.who.username if a.who else "",
            "did": a.did,
            "kind": a.kind,
            "name": a.name,
            "recording": a.recording,
            "at": a.at,
        }
