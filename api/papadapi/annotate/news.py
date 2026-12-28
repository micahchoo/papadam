"""What other people said to a person: notes on their recordings, and answers.

It is read from the notes themselves. A separate list of messages could keep
what was deleted since, or what the person may not read any more.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.guests import new_from_guests
from papadapi.archive.models import MediaStore, TakeBack
from papadapi.common.asks import waiting_requests
from papadapi.common.body import fields_of
from papadapi.common.disk import LEAST_FREE, free_share
from papadapi.common.models import Membership
from papadapi.common.permissions import managed_groups, visible_items

from .changes import changes_to_decide
from .models import Annotation

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

SHOWN = 30


def open_questions(me: User) -> QuerySet[Annotation]:
    """What the collections of *me* want to know, the oldest first."""
    may_answer = Membership.objects.filter(user=me).exclude(
        role=Membership.Role.LISTENER
    )
    answers = Annotation.objects.filter(reply_to=OuterRef("pk"), is_delete=False)
    return (
        Annotation.objects.filter(
            ~Exists(answers),
            is_question=True,
            is_delete=False,
            group__in=may_answer.values("group"),
        )
        .exclude(created_by=me)
        .select_related("created_by", "reply_to")
        .order_by("created_at")
    )


class NewsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        # Before the query: a note that comes meanwhile must stay new
        at = timezone.now()
        me = cast("User", request.user)
        mine = MediaStore.objects.filter(created_by=me, is_delete=False)
        on_mine = [str(uuid) for uuid in mine.values_list("uuid", flat=True)]
        # As a list: a join to the parent note makes Postgres read every note
        my_notes = list(
            Annotation.objects.filter(created_by=me).values_list("pk", flat=True)
        )
        readable = Annotation.objects.filter(visible_items(me), is_delete=False)
        # Only the time of each note; the whole of it for the few that are shown
        to_me = list(
            readable.filter(
                Q(media_reference_id__in=on_mine) | Q(reply_to__in=my_notes)
            )
            .exclude(created_by=me)
            .order_by("-created_at", "-pk")
            .values_list("pk", "created_at")
        )
        latest = [pk for pk, _ in to_me[:SHOWN]]
        whole = readable.select_related("created_by", "reply_to").in_bulk(latest)
        # A note can be deleted between the two reads
        notes = [whole[pk] for pk in latest if pk in whole]
        questions = list(open_questions(me)[:SHOWN])
        uuids = {n.media_reference_id for n in [*notes, *questions]}
        names = {
            str(uuid): name
            for uuid, name in MediaStore.objects.filter(
                uuid__in=uuids, is_delete=False
            ).values_list("uuid", "name")
        }

        def describe(n: Annotation) -> dict[str, Any]:
            return {
                "uuid": str(n.uuid),
                "recording": n.media_reference_id,
                "recording_name": names[n.media_reference_id],
                "group": n.group_id,
                "who": n.created_by.username if n.created_by else "",
                "kind": n.annotation_type,
                "text": n.annotation_text,
                "is_reply": bool(n.reply_to and n.reply_to.created_by_id == me.pk),
                "is_new": n.created_at > me.news_seen_at,
                "created_at": n.created_at,
            }

        def shown(found: list[Annotation]) -> list[dict[str, Any]]:
            return [describe(n) for n in found if n.media_reference_id in names]

        free = free_share() if me.is_superuser else 1
        waiting = TakeBack.objects.filter(decision="", group__in=managed_groups(me))
        return Response(
            {
                "at": at,
                "new": sum(created > me.news_seen_at for _, created in to_me),
                "take_back": waiting.count(),
                "asks": waiting_requests(me).count(),
                "guests": [
                    {
                        "uuid": m.uuid,
                        "name": m.name,
                        "who": m.speaker,
                        "group": m.group_id,
                    }
                    for m in new_from_guests(me)[:SHOWN]
                ],
                "changes": changes_to_decide(me).count(),
                # Percent, for an administrator, and only when it is too little
                "disk_free": int(free * 100) if free < LEAST_FREE else None,
                "questions": shown(questions),
                "items": shown(notes),
            }
        )

    def post(self, request: Request) -> Response:
        """The person has seen everything up to the time ``at`` of the list."""
        try:
            seen = parse_datetime(str(fields_of(request).get("seen")))
        except ValueError:
            seen = None
        if seen is None or timezone.is_naive(seen) or seen > timezone.now():
            return Response({"seen": "Not a time."}, status=status.HTTP_400_BAD_REQUEST)
        me = cast("User", request.user)
        me.news_seen_at = seen
        me.save(update_fields=["news_seen_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)
